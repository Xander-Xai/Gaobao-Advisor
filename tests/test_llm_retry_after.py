"""Bounded retry hints, 429 observation and repair usage accounting.

These are the provider-facing parts of the existing per-call reliability layer,
not a second model gateway. They cover the ordinary chat draft path, the shared
async retry helper and the opt-in repair call.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from email.utils import format_datetime

from server.agent.llm_reliability import (
    bounded_retry_delay,
    retry_after_seconds,
    retry_api_call,
)


class _ProviderError(Exception):
    def __init__(self, status_code: int, headers: dict[str, str] | None = None):
        self.status_code = status_code
        self.headers = headers or {}
        super().__init__(f"HTTP {status_code}")


def _counter_value(counter, **labels) -> float:
    metric = counter.labels(**labels)
    return metric._value.get()


def test_retry_after_seconds_accepts_seconds_and_http_dates():
    assert retry_after_seconds(_ProviderError(429, {"Retry-After": "7"})) == 7.0
    when = datetime.now(timezone.utc) + timedelta(seconds=30)
    value = retry_after_seconds(_ProviderError(429, {"Retry-After": format_datetime(when, usegmt=True)}))
    assert value is not None and 25 <= value <= 35


def test_retry_after_seconds_accepts_rate_limit_reset_hints():
    assert retry_after_seconds(_ProviderError(429, {"x-ratelimit-reset-requests": "1.5s"})) == 1.5
    assert retry_after_seconds(_ProviderError(429, {"x-ratelimit-reset-tokens": "250ms"})) == 0.25
    assert retry_after_seconds(_ProviderError(429, {"x-ratelimit-reset-tokens": "2m"})) == 120.0


def test_retry_after_seconds_ignores_non_429_and_invalid_values():
    assert retry_after_seconds(_ProviderError(500, {"Retry-After": "10"})) is None
    assert retry_after_seconds(_ProviderError(429, {"Retry-After": "not-a-date"})) is None


def test_bounded_retry_delay_honours_the_hint_and_caps_it(monkeypatch):
    assert bounded_retry_delay(_ProviderError(429, {"Retry-After": "3"}), 0, base_delay=1.0) == 3.0
    monkeypatch.setenv("GAOBAO_LLM_MAX_RETRY_AFTER_SECONDS", "5")
    assert bounded_retry_delay(_ProviderError(429, {"Retry-After": "99"}), 0, base_delay=1.0) == 5.0
    assert bounded_retry_delay(_ProviderError(500), 2, base_delay=1.0) == 4.0


async def test_retry_api_call_uses_the_provider_hint_and_records_the_429(monkeypatch):
    from server.metrics import LLM_PROVIDER_429, LLM_RETRY_AFTER_HONORED

    delays: list[float] = []

    async def fake_sleep(delay: float) -> None:
        delays.append(delay)

    monkeypatch.setattr("server.agent.llm_reliability.asyncio.sleep", fake_sleep)
    attempts = {"count": 0}

    async def factory():
        attempts["count"] += 1
        if attempts["count"] == 1:
            raise _ProviderError(429, {"Retry-After": "4"})
        return "ok"

    before_429 = _counter_value(LLM_PROVIDER_429, model="m1", provider="p1")
    before_hint = _counter_value(LLM_RETRY_AFTER_HONORED, model="m1", provider="p1")
    assert await retry_api_call(factory, model="m1", provider="p1") == "ok"
    assert delays == [4.0]
    assert _counter_value(LLM_PROVIDER_429, model="m1", provider="p1") == before_429 + 1
    assert _counter_value(LLM_RETRY_AFTER_HONORED, model="m1", provider="p1") == before_hint + 1


async def test_chat_draft_retry_uses_the_provider_hint(monkeypatch):
    import server.graph.nodes.llm_node as llm_node

    monkeypatch.setenv("LLM_API_KEY", "test-key")
    monkeypatch.setattr(llm_node, "_config", None, raising=False)
    delays: list[float] = []

    async def fake_sleep(delay: float) -> None:
        delays.append(delay)

    monkeypatch.setattr(llm_node.asyncio, "sleep", fake_sleep)
    state = {"template_reply": "fallback"}

    class _Context:
        messages = []
        status = "ok"
        omitted_messages = 0
        estimated_tokens = 0

    async def fake_context(_state, _system_prompt):
        return _Context()

    monkeypatch.setattr(llm_node, "_build_chat_context_async", fake_context)
    attempts = {"count": 0}

    class _Completions:
        async def create(self, **_kwargs):
            attempts["count"] += 1
            if attempts["count"] == 1:
                raise _ProviderError(429, {"Retry-After": "6"})
            raise _ProviderError(400)

    class _Client:
        def __init__(self, **_kwargs):
            self.chat = type("Chat", (), {"completions": _Completions()})()

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_exc):
            return False

    monkeypatch.setattr(llm_node, "AsyncOpenAI", _Client)
    assert await llm_node.generate_chat_candidate(state) == ("fallback", True)
    assert delays == [6.0]


async def test_chat_repair_records_provider_usage(monkeypatch):
    import server.quality.chat_repair as repair

    captured: dict[str, object] = {}

    def fake_observe(**kwargs):
        captured.update(kwargs)

    monkeypatch.setattr(repair, "observe_llm_usage", fake_observe)
    monkeypatch.setenv("CHAT_REWRITE_ENABLED", "true")
    monkeypatch.setenv("LLM_API_KEY", "test-key")

    from types import SimpleNamespace

    message = SimpleNamespace(content="修正后的回答")
    response = SimpleNamespace(
        choices=[SimpleNamespace(message=message)], usage={"prompt_tokens": 11, "completion_tokens": 3}
    )

    class _Completions:
        async def create(self, **_kwargs):
            return response

    class _Client:
        def __init__(self, **_kwargs):
            self.chat = type("Chat", (), {"completions": _Completions()})()

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_exc):
            return False

    monkeypatch.setattr(repair, "AsyncOpenAI", _Client)
    result = await repair.generate_chat_rewrite({"input_text": "问题"}, "原始草稿", ["issue"])
    assert result == "修正后的回答"
    assert captured["kind"] == "chat_repair"
    assert captured["usage"] == response.usage
