"""Offline cost estimates for versioned synthetic model eval reports.

A local rate card or claimed invoice is not provider authentication. Never
convert self-declared usage into an independently reconciled billing claim.
No network, API keys, raw prompts or student data are consumed.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from benchmarks.model_run_comparison import _validate

_MILLION = Decimal(1_000_000)
_QUANTUM = Decimal("0.000001")
_CURRENCIES = ("USD", "CNY")


def _validate_usage(usage: dict[str, Any]) -> tuple[str, int, int, int, int]:
    """Bounded real-usage receipt: no provider authentication is implied."""
    if not isinstance(usage, dict):
        raise ValueError("Usage receipt must be an object")
    model = usage.get("model_id")
    if not isinstance(model, str) or not 1 <= len(model) <= 100:
        raise ValueError("Invalid usage model ID")
    counts = {}
    for field in ("prompt_tokens", "completion_tokens", "cached_tokens", "requests"):
        value = usage.get(field, 0)
        if type(value) is not int or not 0 <= value <= 100_000_000:
            raise ValueError(f"Invalid usage counter: {field}")
        counts[field] = value
    return model, counts["prompt_tokens"], counts["completion_tokens"], counts["cached_tokens"], counts["requests"]


def _money(value: Any) -> Decimal:
    if not isinstance(value, str) or not value or len(value) > 25:
        raise ValueError("Money values must be bounded decimal strings")
    try:
        parsed = Decimal(value)
    except InvalidOperation as exc:
        raise ValueError("Invalid money amount") from exc
    if not parsed.is_finite() or parsed < 0 or parsed > Decimal(100_000):
        raise ValueError("Money is negative, nonfinite or unbounded")
    return parsed


def _validate_rate_card(card: dict[str, Any], model: str) -> tuple[Decimal, Decimal, Decimal | None, str]:
    if not isinstance(card, dict) or card.get("currency") not in _CURRENCIES:
        raise ValueError("Unsupported pricing currency")
    currency = card["currency"]
    required = {
        "model_id",
        "currency",
        "as_of_date",
        "source_url",
        f"input_{currency.lower()}_per_million_tokens",
        f"output_{currency.lower()}_per_million_tokens",
    }
    optional = {f"cache_{currency.lower()}_per_million_tokens"}
    if not required.issubset(card) or not set(card).issubset(required | optional):
        raise ValueError("Frozen pricing snapshot schema mismatch")
    if card["model_id"] != model:
        raise ValueError("Model and rate-card model must match")
    try:
        date.fromisoformat(card["as_of_date"])
    except (ValueError, TypeError) as exc:
        raise ValueError("Invalid pricing date") from exc
    url = card["source_url"]
    if not isinstance(url, str) or not url.startswith("https://") or len(url) > 500:
        raise ValueError("Source must be a bounded HTTPS URL")
    cache_key = f"cache_{currency.lower()}_per_million_tokens"
    cache_price = _money(card[cache_key]) if cache_key in card else None
    return (
        _money(card[f"input_{currency.lower()}_per_million_tokens"]),
        _money(card[f"output_{currency.lower()}_per_million_tokens"]),
        cache_price,
        currency,
    )


def estimate_synthetic_model_cost(
    report: dict[str, Any], rate_card: dict[str, Any], invoice: dict[str, Any] | None = None
) -> dict[str, Any]:
    """Estimate under a supplied price snapshot, never assert actual charges."""
    _validate(report)
    in_price, out_price, cache_price, currency = _validate_rate_card(rate_card, report["model_id"])
    prompt = report["provider_prompt_tokens"]
    completion = report["provider_completion_tokens"]
    cached = report.get("provider_cached_tokens") or 0
    billable_prompt = max(0, prompt - cached) if cache_price is not None else prompt
    estimated = (
        Decimal(billable_prompt) * in_price + Decimal(cached) * (cache_price or 0) + Decimal(completion) * out_price
    ) / _MILLION
    billed_key = f"billed_{currency.lower()}"
    claimed_invoice = None
    if invoice is not None:
        required = {"run_id", "model_id", "prompt_tokens", "completion_tokens", billed_key}
        if not isinstance(invoice, dict) or set(invoice) != required:
            raise ValueError("Invoice claim schema mismatch")
        if (
            invoice["run_id"] != report["run_id"]
            or invoice["model_id"] != report["model_id"]
            or type(invoice["prompt_tokens"]) is not int
            or type(invoice["completion_tokens"]) is not int
            or invoice["prompt_tokens"] != prompt
            or invoice["completion_tokens"] != completion
        ):
            raise ValueError("Invoice claim disagrees with frozen run usage")
        claimed_invoice = str(_money(invoice[billed_key]).quantize(_QUANTUM))
    digest = hashlib.sha256(json.dumps(rate_card, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()
    # Currency is never mixed: a CNY snapshot produces only CNY amounts.
    return {
        "kind": "SELF_DECLARED_SYNTHETIC_COST_ESTIMATE",
        "run_id": report["run_id"],
        "model_id": report["model_id"],
        "data_profile": "SYNTHETIC_DEMO",
        "currency": currency,
        "pricing_as_of_date": rate_card["as_of_date"],
        "pricing_snapshot_sha256": digest,
        "source_url": rate_card["source_url"],
        "usage_source": "OPENAI_COMPATIBLE_REPORTED_USAGE",
        "prompt_tokens": prompt,
        "completion_tokens": completion,
        "cached_tokens": cached,
        f"estimated_cost_{currency.lower()}": str(estimated.quantize(_QUANTUM)),
        f"declared_invoice_cost_{currency.lower()}": claimed_invoice,
        f"estimated_cost_per_passing_case_{currency.lower()}": (
            str((estimated / Decimal(report["passed"])).quantize(_QUANTUM)) if report["passed"] else None
        ),
        "pricing_independently_verified": False,
        "provider_execution_independently_verified": False,
        "provider_billing_reconciled": False,
        "real_admissions_accuracy": "NOT_MEASURED",
        "production_deployment_authorized": False,
    }


def estimate_reported_usage_cost(usage: dict[str, Any], rate_card: dict[str, Any]) -> dict[str, Any]:
    """Bounded estimate from self-declared provider usage; never a billing claim."""
    model, prompt, completion, cached, requests = _validate_usage(usage)
    in_price, out_price, cache_price, currency = _validate_rate_card(rate_card, model)
    billable_prompt = max(0, prompt - cached) if cache_price is not None else prompt
    estimated = (
        Decimal(billable_prompt) * in_price + Decimal(cached) * (cache_price or 0) + Decimal(completion) * out_price
    ) / _MILLION
    digest = hashlib.sha256(json.dumps(rate_card, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()
    return {
        "kind": "SELF_DECLARED_REAL_USAGE_COST_ESTIMATE",
        "model_id": model,
        "currency": currency,
        "pricing_as_of_date": rate_card["as_of_date"],
        "pricing_snapshot_sha256": digest,
        "source_url": rate_card["source_url"],
        "usage_source": "OPENAI_COMPATIBLE_REPORTED_USAGE",
        "prompt_tokens": prompt,
        "completion_tokens": completion,
        "cached_tokens": cached,
        "requests": requests,
        f"estimated_cost_{currency.lower()}": str(estimated.quantize(_QUANTUM)),
        "pricing_independently_verified": False,
        "provider_execution_independently_verified": False,
        "provider_billing_reconciled": False,
        "declared_invoice_cost": "NOT_AVAILABLE",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path)
    parser.add_argument("--usage-report", type=Path, help="Bounded self-declared real provider usage")
    parser.add_argument("--rate-card", required=True, type=Path)
    parser.add_argument("--invoice-claim", type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args(argv)
    if (args.report is None) == (args.usage_report is None):
        parser.error("Provide exactly one of --report or --usage-report")
    rate_card = json.loads(args.rate_card.read_text(encoding="utf-8"))
    if args.usage_report is not None:
        result = estimate_reported_usage_cost(json.loads(args.usage_report.read_text(encoding="utf-8")), rate_card)
        label = "SELF_DECLARED_REAL_USAGE_COST_ESTIMATE"
    else:
        result = estimate_synthetic_model_cost(
            json.loads(args.report.read_text(encoding="utf-8")),
            rate_card,
            json.loads(args.invoice_claim.read_text(encoding="utf-8")) if args.invoice_claim else None,
        )
        label = "SELF_DECLARED_SYNTHETIC_COST_ESTIMATE"
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{label} (not provider billing)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
