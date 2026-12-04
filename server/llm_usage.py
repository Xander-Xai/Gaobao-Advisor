"""Provider usage observation for the existing Prometheus metrics.

This is an observation layer only. It reads the usage object the provider SDK
already returns, records token/latency metrics, and optionally estimates cost
from an operator-supplied rate card. It never proxies a model call, never
replaces the provider client and never claims an actual invoice.
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any
from urllib.parse import urlparse

logger = logging.getLogger(__name__)

_MILLION = Decimal(1_000_000)


@dataclass(frozen=True)
class Usage:
    """A provider-reported usage row plus its provenance."""

    input_tokens: int | None
    output_tokens: int | None
    cached_tokens: int | None
    source: str = "provider"


def _as_count(value: Any) -> int | None:
    return value if type(value) is int and value >= 0 else None


def extract_usage(usage: Any) -> Usage | None:
    """Normalise OpenAI-compatible and LangChain usage objects.

    Supports ``prompt_tokens``/``completion_tokens``, ``input_tokens``/
    ``output_tokens``, ``prompt_tokens_details.cached_tokens``,
    ``prompt_cache_hit_tokens`` and ``input_token_details.cache_read``.
    Returns ``None`` when the provider did not report any token count.
    """
    if usage is None:
        return None

    if isinstance(usage, dict):
        input_tokens = _as_count(usage.get("input_tokens"))
        if input_tokens is None:
            input_tokens = _as_count(usage.get("prompt_tokens"))
        output_tokens = _as_count(usage.get("output_tokens"))
        if output_tokens is None:
            output_tokens = _as_count(usage.get("completion_tokens"))
        cached_tokens = _as_count(usage.get("prompt_cache_hit_tokens"))
        if cached_tokens is None:
            cached_tokens = _as_count(usage.get("cached_tokens"))
        if cached_tokens is None:
            cached_tokens = _as_count(usage.get("cache_read"))
        details = usage.get("prompt_tokens_details")
        if cached_tokens is None and isinstance(details, dict):
            cached_tokens = _as_count(details.get("cached_tokens"))
        input_details = usage.get("input_token_details")
        if cached_tokens is None and isinstance(input_details, dict):
            cached_tokens = _as_count(input_details.get("cache_read"))
    else:
        input_tokens = _as_count(getattr(usage, "prompt_tokens", None))
        if input_tokens is None:
            input_tokens = _as_count(getattr(usage, "input_tokens", None))
        output_tokens = _as_count(getattr(usage, "completion_tokens", None))
        if output_tokens is None:
            output_tokens = _as_count(getattr(usage, "output_tokens", None))
        cached_tokens = _as_count(getattr(usage, "prompt_cache_hit_tokens", None))
        details = getattr(usage, "prompt_tokens_details", None)
        if cached_tokens is None and details is not None:
            cached_tokens = _as_count(getattr(details, "cached_tokens", None))

    if input_tokens is None and output_tokens is None:
        return None
    return Usage(
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        cached_tokens=cached_tokens,
        source="provider",
    )


def provider_label(base_url: str | None) -> str:
    """Return a bounded provider host label suitable for metric labels."""
    host = urlparse(str(base_url or "")).netloc.strip()
    return host[:120] if host else "unknown"


def _rate(name: str) -> Decimal | None:
    raw = os.getenv(name, "").strip()
    if not raw:
        return None
    try:
        value = Decimal(raw)
    except InvalidOperation:
        logger.warning("%s is not a decimal; cost estimation disabled", name)
        return None
    if not value.is_finite() or value < 0:
        logger.warning("%s is negative or non-finite; cost estimation disabled", name)
        return None
    return value


def estimate_cost_cny(usage: Usage | None) -> Decimal | None:
    """Estimate cost only when the operator supplied a matching rate card.

    Rates are CNY per million tokens. When a cached-input rate is present the
    cached prompt tokens are priced separately; otherwise the full prompt is
    priced at the input rate. This is a local estimate, not a provider bill.
    """
    if usage is None:
        return None
    input_rate = _rate("GAOBAO_LLM_INPUT_COST_CNY_PER_MILLION")
    output_rate = _rate("GAOBAO_LLM_OUTPUT_COST_CNY_PER_MILLION")
    if input_rate is None or output_rate is None:
        return None

    input_tokens = usage.input_tokens or 0
    output_tokens = usage.output_tokens or 0
    cached_tokens = min(usage.cached_tokens or 0, input_tokens)
    cached_rate = _rate("GAOBAO_LLM_CACHED_INPUT_COST_CNY_PER_MILLION")
    if cached_rate is None:
        billable_input = input_tokens
        cached_cost = Decimal(0)
    else:
        billable_input = input_tokens - cached_tokens
        cached_cost = Decimal(cached_tokens) * cached_rate
    cost = (Decimal(billable_input) * input_rate + cached_cost + Decimal(output_tokens) * output_rate) / _MILLION
    return cost.quantize(Decimal("0.000000001"))


def observe_llm_usage(
    *,
    model: str,
    provider: str,
    kind: str,
    usage: Any,
    latency_seconds: float | None = None,
    calls: int = 1,
) -> Usage | None:
    """Record usage and latency through the existing metrics registry.

    A missing provider usage object is recorded as an ``unavailable`` call so a
    caller can see coverage; no token or cost value is invented.
    """
    parsed = extract_usage(usage)
    usage_source = parsed.source if parsed is not None else "unavailable"
    cost = estimate_cost_cny(parsed)
    try:
        from server.metrics import record_llm_call, record_llm_usage

        record_llm_call(model or "unknown", provider or "unknown")
        record_llm_usage(
            model=model or "unknown",
            provider=provider or "unknown",
            kind=kind,
            usage_source=usage_source,
            input_tokens=parsed.input_tokens if parsed else None,
            output_tokens=parsed.output_tokens if parsed else None,
            cached_tokens=parsed.cached_tokens if parsed else None,
            latency_seconds=latency_seconds,
            estimated_cost_cny=float(cost) if cost is not None else None,
            calls=calls,
        )
    except Exception:
        logger.warning("Failed to record LLM usage metrics", exc_info=True)

    logger.info(
        "llm_usage kind=%s model=%s provider=%s usage_source=%s input_tokens=%s "
        "output_tokens=%s cached_tokens=%s latency_ms=%s estimated_cost_cny=%s billing_status=NOT_REPORTED",
        kind,
        model or "unknown",
        provider or "unknown",
        usage_source,
        parsed.input_tokens if parsed else None,
        parsed.output_tokens if parsed else None,
        parsed.cached_tokens if parsed else None,
        int(latency_seconds * 1000) if latency_seconds is not None else None,
        str(cost) if cost is not None else None,
    )
    return parsed
