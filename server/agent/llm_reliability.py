"""LLM reliability utilities — retry, context trimming, token estimation.

Migrated and adapted from the upstream private agent's AgentCore patterns:
- _retry_api_call  (backend/agent/core.py:31-51)
- _trim_messages  (backend/agent/core.py:54-69)
- _estimate_tokens (backend/agent/langchain_agent.py:37-39)

Design:
- All functions are stateless and thread-safe.
- `retry_api_call` accepts a coroutine factory (not a coroutine) so each
  retry attempt gets a fresh API call, avoiding "can't reuse already consumed
  coroutine" errors.
- `trim_messages` preserves system prompt + recent N rounds of conversation.
- `estimate_tokens` uses a conservative heuristic for Chinese text (~1.5 chars/token).
"""

from __future__ import annotations

import asyncio
import logging
import os
import time
from collections.abc import Callable, Coroutine
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any, TypeVar

logger = logging.getLogger(__name__)

# ── Constants ──────────────────────────────────────────────────────
MAX_RETRIES = 2
# A hard ceiling on retries regardless of the caller-supplied budget. A provider
# outage or a misconfigured caller must never turn into an unbounded retry loop.
HARD_MAX_RETRIES = 4
RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}
MAX_HISTORY_ROUNDS = 20  # Keep system + recent 20 rounds (40 messages)
SUMMARY_TOKEN_BUDGET = 2000  # Trigger LLM summary if older messages exceed this
DEFAULT_MAX_RETRY_AFTER_SECONDS = 30.0
MAX_RETRY_AFTER_SECONDS = 120.0
DEFAULT_MAX_RETRY_ELAPSED_SECONDS = 60.0
MAX_RETRY_ELAPSED_SECONDS = 600.0

# Transient transport errors carry no HTTP status. They are named rather than
# imported so this module works without the optional OpenAI/httpx clients.
_TRANSIENT_ERROR_NAMES = frozenset(
    {
        "APIConnectionError",
        "APITimeoutError",
        "OpenAIConnectionError",
        "ConnectError",
        "ConnectTimeout",
        "NetworkError",
        "PoolTimeout",
        "ReadTimeout",
        "RemoteProtocolError",
        "TimeoutException",
        "TransportError",
        "WriteTimeout",
    }
)

T = TypeVar("T")


def max_retry_after_seconds() -> float:
    """Operator-bounded upper limit for a provider retry hint."""
    raw = os.getenv("GAOBAO_LLM_MAX_RETRY_AFTER_SECONDS", "").strip()
    if not raw:
        return DEFAULT_MAX_RETRY_AFTER_SECONDS
    try:
        value = float(raw)
    except ValueError:
        logger.warning("GAOBAO_LLM_MAX_RETRY_AFTER_SECONDS is not a number; using the default bound")
        return DEFAULT_MAX_RETRY_AFTER_SECONDS
    if not 1.0 <= value <= MAX_RETRY_AFTER_SECONDS:
        logger.warning("GAOBAO_LLM_MAX_RETRY_AFTER_SECONDS is outside 1..120; using the default bound")
        return DEFAULT_MAX_RETRY_AFTER_SECONDS
    return value


def max_retry_elapsed_seconds() -> float:
    """Operator-bounded wall-clock budget for a single retry sequence.

    Retries stop when the next attempt would cross this deadline, so a slow
    provider cannot keep a worker inside one call beyond the configured budget.
    """
    raw = os.getenv("GAOBAO_LLM_RETRY_MAX_ELAPSED_SECONDS", "").strip()
    if not raw:
        return DEFAULT_MAX_RETRY_ELAPSED_SECONDS
    try:
        value = float(raw)
    except ValueError:
        logger.warning("GAOBAO_LLM_RETRY_MAX_ELAPSED_SECONDS is not a number; using the default bound")
        return DEFAULT_MAX_RETRY_ELAPSED_SECONDS
    if not 1.0 <= value <= MAX_RETRY_ELAPSED_SECONDS:
        logger.warning(
            "GAOBAO_LLM_RETRY_MAX_ELAPSED_SECONDS is outside 1..%s; using the default bound",
            MAX_RETRY_ELAPSED_SECONDS,
        )
        return DEFAULT_MAX_RETRY_ELAPSED_SECONDS
    return value


def is_retryable_error(exc: BaseException) -> bool:
    """True for an HTTP 429/5xx or a transient transport error.

    Only a bounded provider hint set (429/500/502/503/504) and connection or
    timeout class errors are retried. Everything else is the caller's error and
    must propagate unchanged — no silent local/mock fallback.
    """
    status = _status_code(exc)
    if status is not None:
        return status in RETRYABLE_STATUS_CODES
    if isinstance(exc, (ConnectionError, TimeoutError)):
        return True
    name = type(exc).__name__
    if name in _TRANSIENT_ERROR_NAMES:
        return True
    # Provider SDKs commonly subclass their transport error without keeping
    # the exact base-class name (observed: ``OpenAIConnectionError`` from the
    # MiniMax-compatible endpoint). Retry any explicit *ConnectionError /
    # *TimeoutError class as well as the named set above.
    return name.endswith(("ConnectionError", "TimeoutError"))


def _status_code(exc: BaseException) -> int | None:
    status = getattr(exc, "status_code", None) or getattr(exc, "code", None)
    return status if isinstance(status, int) else None


def _headers(exc: BaseException) -> Any:
    for attribute in ("headers", "response_headers"):
        value = getattr(exc, attribute, None)
        if value is not None:
            return value
    response = getattr(exc, "response", None)
    return getattr(response, "headers", None)


def _header_value(headers: Any, name: str) -> str | None:
    if headers is None:
        return None
    try:
        value = headers.get(name)
    except AttributeError:
        return None
    if value is None:
        try:
            value = headers.get(name.title())
        except AttributeError:
            return None
    return str(value).strip() if value is not None else None


def retry_after_seconds(exc: BaseException) -> float | None:
    """Return the provider's bounded retry hint in seconds, if present.

    Supports ``Retry-After`` seconds or an HTTP date, plus the rate-limit reset
    headers some compatible providers return instead. The caller caps the value
    with :func:`max_retry_after_seconds` so a hostile or stale header cannot
    stall the request indefinitely.
    """
    if _status_code(exc) != 429:
        return None
    headers = _headers(exc)
    value = _header_value(headers, "retry-after")
    if value:
        try:
            return max(0.0, float(value))
        except ValueError:
            try:
                when = parsedate_to_datetime(value)
            except (TypeError, ValueError):
                when = None
            if when is not None:
                if when.tzinfo is None:
                    when = when.replace(tzinfo=timezone.utc)
                return max(0.0, (when - datetime.now(timezone.utc)).total_seconds())
    for name in ("x-ratelimit-reset-requests", "x-ratelimit-reset-tokens"):
        raw = _header_value(headers, name)
        if not raw:
            continue
        # Common forms: "1s", "500ms", "1m30s", "2". Parse a leading number and
        # treat a bare number as seconds.
        text = raw.strip().lower()
        try:
            if text.endswith("ms"):
                return max(0.0, float(text[:-2]) / 1000.0)
            if text.endswith("s"):
                return max(0.0, float(text[:-1]))
            if text.endswith("m"):
                return max(0.0, float(text[:-1]) * 60.0)
            return max(0.0, float(text))
        except ValueError:
            continue
    return None


def bounded_retry_delay(
    exc: BaseException,
    attempt: int,
    *,
    base_delay: float = 1.0,
    max_delay: float | None = None,
) -> float:
    """Compute the next bounded retry delay, honouring a provider hint."""
    cap = max_delay if max_delay is not None else max_retry_after_seconds()
    hinted = retry_after_seconds(exc)
    if hinted is not None:
        return min(hinted, cap)
    return min(base_delay * (2**attempt), cap)


# ── Retry logic ────────────────────────────────────────────────────


def _retry_budget(max_elapsed_seconds: float | None) -> float:
    if max_elapsed_seconds is None:
        return max_retry_elapsed_seconds()
    try:
        value = float(max_elapsed_seconds)
    except (TypeError, ValueError):
        return max_retry_elapsed_seconds()
    if value <= 0:
        return 0.0
    return min(value, MAX_RETRY_ELAPSED_SECONDS)


def _retry_cap(max_retries: int) -> int:
    try:
        requested = int(max_retries)
    except (TypeError, ValueError):
        requested = MAX_RETRIES
    return max(0, min(requested, HARD_MAX_RETRIES))


def _record_retry(exc: BaseException, model: str, provider: str, _log: logging.Logger) -> None:
    try:
        from server.metrics import record_llm_retry

        status = _status_code(exc)
        record_llm_retry(
            model,
            provider,
            status if status is not None else type(exc).__name__,
            retry_after_used=retry_after_seconds(exc) is not None,
        )
    except Exception:
        _log.debug("Failed to record LLM retry metrics", exc_info=True)


async def retry_api_call(
    coro_factory: Callable[[], Coroutine[Any, Any, T]],
    max_retries: int = MAX_RETRIES,
    base_delay: float = 1.0,
    logger_name: str = __name__,
    *,
    model: str = "unknown",
    provider: str = "unknown",
    max_elapsed_seconds: float | None = None,
) -> T:
    """Call *coro_factory* and retry transient failures with bounded backoff.

    Retries cover HTTP 429/500/502/503/504 and named connection/timeout errors.
    A provider ``Retry-After`` hint is honoured up to an operator bound. The
    loop is always finite: at most :data:`HARD_MAX_RETRIES` retries and never
    past a wall-clock budget, so a provider outage cannot become a retry storm.

    Args:
        coro_factory: Factory that returns a new coroutine each call.
            Must be a callable, not a coroutine — each retry needs
            a fresh API call object.
        max_retries: Requested retries (clamped to ``HARD_MAX_RETRIES``).
        base_delay: Base delay in seconds (doubles each retry).
        logger_name: Logger name for warnings.
        max_elapsed_seconds: Optional wall-clock retry budget.

    Returns:
        The coroutine result.

    Raises:
        The last exception if retries are exhausted, the budget is spent, or
        the error is not retryable. Never substitutes a fallback result.
    """
    _log = logging.getLogger(logger_name)
    retries = _retry_cap(max_retries)
    budget = _retry_budget(max_elapsed_seconds)
    started = time.monotonic()

    for attempt in range(retries + 1):
        try:
            return await coro_factory()
        except Exception as e:
            if attempt >= retries or not is_retryable_error(e):
                raise
            delay = bounded_retry_delay(e, attempt, base_delay=base_delay)
            if time.monotonic() - started + delay > budget:
                _log.warning("API call failed (%s); retry budget exhausted", type(e).__name__)
                raise
            _log.warning(
                "API call failed (%s), retry %d/%d in %.1fs...",
                type(e).__name__,
                attempt + 1,
                retries,
                delay,
            )
            _record_retry(e, model, provider, _log)
            await asyncio.sleep(delay)

    raise AssertionError("unreachable retry loop")  # pragma: no cover


def retry_call(
    call_factory: Callable[[], T],
    max_retries: int = MAX_RETRIES,
    base_delay: float = 1.0,
    logger_name: str = __name__,
    *,
    model: str = "unknown",
    provider: str = "unknown",
    max_elapsed_seconds: float | None = None,
) -> T:
    """Synchronous counterpart to :func:`retry_api_call`.

    Used by the synchronous LangChain provider path so its model attempts get
    the same bounded transient-error retry rather than a single raw call.
    """
    _log = logging.getLogger(logger_name)
    retries = _retry_cap(max_retries)
    budget = _retry_budget(max_elapsed_seconds)
    started = time.monotonic()

    for attempt in range(retries + 1):
        try:
            return call_factory()
        except Exception as e:
            if attempt >= retries or not is_retryable_error(e):
                raise
            delay = bounded_retry_delay(e, attempt, base_delay=base_delay)
            if time.monotonic() - started + delay > budget:
                _log.warning("API call failed (%s); retry budget exhausted", type(e).__name__)
                raise
            _log.warning(
                "API call failed (%s), retry %d/%d in %.1fs...",
                type(e).__name__,
                attempt + 1,
                retries,
                delay,
            )
            _record_retry(e, model, provider, _log)
            time.sleep(delay)

    raise AssertionError("unreachable retry loop")  # pragma: no cover


def _extract_status(exc: Exception) -> int | None:
    """Try to extract an HTTP status code from an exception."""
    status = getattr(exc, "status_code", None) or getattr(exc, "code", None)
    return status if isinstance(status, int) else None


# ── Context trimming ──────────────────────────────────────────────


def trim_messages(
    messages: list[dict],
    max_rounds: int = MAX_HISTORY_ROUNDS,
) -> list[dict]:
    """Trim message history to keep system prompt + recent *max_rounds*.

    One round = 1 user message + 1 assistant message (or tool chain).
    Older messages beyond the limit are discarded.

    Args:
        messages: Full message list (first element assumed to be system).
        max_rounds: Number of recent rounds to keep.

    Returns:
        Trimmed message list (always includes the system prompt).
    """
    if not messages:
        return messages

    # Find system prompt(s) — keep all system messages at the front
    system_messages: list[dict] = []
    non_system_start = 0
    for i, msg in enumerate(messages):
        if msg.get("role") == "system":
            system_messages.append(msg)
        else:
            non_system_start = i
            break

    non_system = messages[non_system_start:]
    max_to_keep = max_rounds * 2  # user + assistant per round

    if len(non_system) <= max_to_keep:
        return messages

    dropped = len(non_system) - max_to_keep
    kept = non_system[-max_to_keep:]

    logger.info(
        "Context trimmed: dropped %d old messages, keeping %d recent (system=%d)",
        dropped,
        len(kept),
        len(system_messages),
    )

    return system_messages + kept


# ── Token estimation ──────────────────────────────────────────────


def estimate_tokens(text: str | None) -> int:
    """Rough token count for Chinese text (~1.5 chars per token).

    English text is closer to 4 chars/token; this is intentionally
    conservative (overestimates slightly) to avoid exceeding context limits.
    """
    if not text:
        return 0
    return max(1, len(text) // 2)


def estimate_messages_tokens(messages: list[dict]) -> int:
    """Estimate total tokens in a message list."""
    total = 0
    for msg in messages:
        content = msg.get("content", "")
        if isinstance(content, str):
            total += estimate_tokens(content)
        total += 4  # Overhead per message (role markers, etc.)
    return total


# ── Build user message context ─────────────────────────────────────


def build_llm_context(state: dict[str, Any]) -> str:
    """Build the user message context string from graph state.

    This replaces the inline logic previously in llm_node._build_user_message,
    making it reusable for both sync and async paths.
    """
    reasoning = state.get("reasoning", "")
    emotion = state.get("emotion_state", "🟢")
    heuristics = state.get("decision_heuristics", [])

    parts = [f"以下是分析上下文：\n{reasoning}"]

    if emotion and emotion != "🟢":
        parts.append(f"⚠️ 用户情绪状态：{emotion}（请先共情再给建议）")

    if heuristics:
        parts.append(f"决策启发：{'; '.join(heuristics[:5])}")

    # Knowledge-evidence boundary. The model must never upgrade "no evidence"
    # into a confident factual claim, and must cite evidence when it has it.
    rag_state = state.get("rag_state", "")
    rag_evidence = bool(state.get("rag_evidence"))
    sources = state.get("rag_sources") or []
    if rag_state == "RAG_ENABLED":
        if rag_evidence and sources:
            labels = "、".join(str(s.get("source", "")) for s in sources[:5] if s.get("source"))
            parts.append(
                f"知识库证据来源：{labels}。"
                "请仅基于上述检索到的证据作答，并在相关结论后以「（来源：<来源标记>）」的形式引用。"
            )
        else:
            parts.append(
                "知识库已启用，但未检索到与该问题直接相关的证据。"
                "严禁编造或凭记忆杜撰结论；若无法从已知证据验证，请明确说明"
                "「当前知识库未收录相关依据，无法验证」，并建议用户补充信息或查阅官方渠道。"
            )
    elif rag_state in ("RAG_DISABLED", "RAG_ERROR"):
        reason = state.get("rag_reason") or "知识检索不可用"
        parts.append(
            f"⚠️ 知识检索不可用（{reason}）。不得声称引用了知识库；涉及具体政策或数据时必须说明无法通过知识库验证。"
        )

    parts.append("请基于以上信息，用你的人设和表达方式，给出回复。")

    return "\n\n".join(parts)
