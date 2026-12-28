"""F06 — every enabled provider path must pass the shared LLM governor seam.

These tests are deterministic and offline: the provider SDK is replaced with a
fake, and the governor is replaced with a spy/rejector. No paid call occurs.
"""

from __future__ import annotations

import types
from unittest.mock import MagicMock

import pytest

from server.services import llm_call_guard
from server.services.llm_governor import Lease, LLMQuotaExceeded


class SpyGovernor:
    def __init__(self) -> None:
        self.acquires: list[tuple[str, str]] = []
        self.settles = 0
        self.releases = 0

    def acquire(self, provider, *, model="", operation="chat", estimated_input_tokens=0, reserved_output_tokens=None):
        self.acquires.append((provider, operation))
        return Lease(provider, model, operation, "lease-spy", 0, "local")

    def settle(self, lease, *, input_tokens=None, output_tokens=None):
        self.settles += 1
        lease.settled = True

    def release(self, lease):
        self.releases += 1
        lease.settled = True


class RejectGovernor:
    def __init__(self) -> None:
        self.attempts = 0

    def acquire(self, provider, **kwargs):
        self.attempts += 1
        raise LLMQuotaExceeded("rpm", provider=provider)

    def settle(self, lease, **kwargs):  # pragma: no cover - never reached
        raise AssertionError("settle must not run when admission is refused")

    def release(self, lease, **kwargs):  # pragma: no cover - never reached
        raise AssertionError("release must not run when admission is refused")


def _fake_response(content: str):
    return types.SimpleNamespace(
        choices=[types.SimpleNamespace(message=types.SimpleNamespace(content=content))],
        usage=None,
    )


# ── chat rewrite ───────────────────────────────────────────────────
class _FakeChatCompletions:
    def __init__(self, response):
        self._response = response
        self.calls = 0

    async def create(self, **kwargs):
        self.calls += 1
        return self._response


class _FakeAsyncClient:
    def __init__(self, response):
        self.chat = types.SimpleNamespace(completions=_FakeChatCompletions(response))

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False


@pytest.mark.asyncio
async def test_chat_rewrite_goes_through_governor(monkeypatch):
    from server.quality import chat_repair

    spy = SpyGovernor()
    monkeypatch.setattr(llm_call_guard, "get_governor", lambda: spy)
    monkeypatch.setenv("CHAT_REWRITE_ENABLED", "true")
    monkeypatch.setattr(
        chat_repair,
        "load_llm_config",
        lambda: {"api_key": "k", "base_url": "http://fake", "model": "m", "timeout": 5},
    )
    monkeypatch.setattr(chat_repair, "AsyncOpenAI", lambda **kwargs: _FakeAsyncClient(_fake_response("fixed")))

    result = await chat_repair.generate_chat_rewrite({"input_text": "q"}, "draft", ["issue"])
    assert result == "fixed"
    assert spy.acquires == [("fake", "chat_repair")]
    assert spy.settles == 1


@pytest.mark.asyncio
async def test_chat_rewrite_quota_rejection_skips_provider(monkeypatch):
    from server.quality import chat_repair

    reject = RejectGovernor()
    monkeypatch.setattr(llm_call_guard, "get_governor", lambda: reject)
    monkeypatch.setenv("CHAT_REWRITE_ENABLED", "true")
    monkeypatch.setattr(
        chat_repair,
        "load_llm_config",
        lambda: {"api_key": "k", "base_url": "http://fake", "model": "m", "timeout": 5},
    )

    def _must_not_construct(**kwargs):
        raise AssertionError("provider must not be constructed after quota rejection")

    monkeypatch.setattr(chat_repair, "AsyncOpenAI", _must_not_construct)

    result = await chat_repair.generate_chat_rewrite({"input_text": "q"}, "draft", ["issue"])
    assert result is None
    assert reject.attempts == 1


# ── judge ──────────────────────────────────────────────────────────
@pytest.mark.asyncio
async def test_judge_calls_go_through_governor(monkeypatch):
    from quality.judge import judge_router
    from quality.judge.scorecard import DIMENSION_WEIGHTS
    from server.graph.nodes import judge_node

    spy = SpyGovernor()
    monkeypatch.setattr(llm_call_guard, "get_governor", lambda: spy)
    monkeypatch.setattr(
        judge_router,
        "load_llm_config",
        lambda: {"api_key": "k", "base_url": "http://fake", "model": "m"},
    )

    class _FakeJudgeClient(_FakeAsyncClient):
        def __init__(self, response):
            super().__init__(response)
            self.base_url = "http://fake"

    monkeypatch.setattr(
        judge_router,
        "AsyncOpenAI",
        lambda **kwargs: _FakeJudgeClient(_fake_response('{"score": 90, "reason": "ok"}')),
    )

    result = judge_node.quality_judge_node(
        {"reply": "答案", "input_text": "问题", "defer_quality_persistence": True}
    )

    assert result["quality_scored"] is True
    assert spy.acquires == [("fake", "judge")] * len(DIMENSION_WEIGHTS)
    assert spy.settles == len(DIMENSION_WEIGHTS)


@pytest.mark.asyncio
async def test_judge_quota_rejection_skips_provider(monkeypatch):
    from quality.judge import judge_router
    from quality.judge.scorecard import DIMENSION_WEIGHTS
    from server.graph.nodes import judge_node

    reject = RejectGovernor()
    monkeypatch.setattr(llm_call_guard, "get_governor", lambda: reject)
    monkeypatch.setattr(
        judge_router,
        "load_llm_config",
        lambda: {"api_key": "k", "base_url": "http://fake", "model": "m"},
    )
    create_calls: list[dict] = []

    class _CountingChatCompletions:
        async def create(self, **kwargs):
            create_calls.append(kwargs)
            return _fake_response('{"score": 90, "reason": "ok"}')

    class _CountingJudgeClient:
        base_url = "http://fake"

        def __init__(self):
            self.chat = types.SimpleNamespace(completions=_CountingChatCompletions())

    monkeypatch.setattr(judge_router, "AsyncOpenAI", lambda **kwargs: _CountingJudgeClient())

    result = judge_node.quality_judge_node(
        {"reply": "答案", "input_text": "问题", "defer_quality_persistence": True}
    )

    assert result["quality_scored"] is False
    assert reject.attempts == len(DIMENSION_WEIGHTS)
    assert create_calls == []


# ── memory summarizer ──────────────────────────────────────────────
@pytest.mark.asyncio
async def test_memory_summarizer_goes_through_governor(monkeypatch):
    import openai

    from server.agent.memory_manager import DefaultMemoryManager

    spy = SpyGovernor()
    monkeypatch.setattr(llm_call_guard, "get_governor", lambda: spy)
    monkeypatch.setattr(
        "config.loader.load_llm_config",
        lambda: {"api_key": "k", "base_url": "http://fake", "model": "m"},
    )
    monkeypatch.setattr(openai, "AsyncOpenAI", lambda **kwargs: _FakeAsyncClient(_fake_response("summary")))

    manager = DefaultMemoryManager()
    text = await manager._default_llm_summarize([{"role": "user", "content": "hello"}])
    assert text == "summary"
    assert spy.acquires == [("fake", "summarize")]
    assert spy.settles == 1


# ── embeddings ─────────────────────────────────────────────────────
@pytest.mark.asyncio
async def test_embedding_goes_through_governor(monkeypatch):
    import openai

    from server.services.kb_retriever import OpenAIEmbedding

    spy = SpyGovernor()
    monkeypatch.setattr(llm_call_guard, "get_governor", lambda: spy)
    monkeypatch.setattr(openai, "OpenAI", lambda **kwargs: MagicMock())

    provider = OpenAIEmbedding(api_key="k", base_url="http://fake")
    fake_client = MagicMock()
    fake_client.embeddings.create.return_value = types.SimpleNamespace(
        data=[types.SimpleNamespace(embedding=[0.1, 0.2])], usage=None
    )
    provider._client = fake_client

    vectors = provider.embed(["alpha", "beta"])
    assert len(vectors) == 1
    assert spy.acquires == [("fake", "embedding")]
    assert fake_client.embeddings.create.call_count == 1


# ── voice ──────────────────────────────────────────────────────────
@pytest.mark.asyncio
async def test_voice_render_goes_through_governor(monkeypatch):
    import openai

    from server.services.voice import VoiceService

    spy = SpyGovernor()
    monkeypatch.setattr(llm_call_guard, "get_governor", lambda: spy)
    monkeypatch.setattr(openai, "OpenAI", lambda **kwargs: MagicMock())

    svc = VoiceService()
    svc.chat_api_key = "k"
    fake_client = MagicMock()
    fake_client.chat.completions.create.return_value = _fake_response("oral")
    # VoiceService constructs OpenAI inside the call; patch the symbol it imports.
    monkeypatch.setattr(openai, "OpenAI", lambda **kwargs: fake_client)

    result = await svc.render_voice_reply("text", scene="gaokao")
    assert result == "oral"
    assert spy.acquires == [("dashscope", "voice")]
    assert spy.settles == 1


@pytest.mark.asyncio
async def test_voice_quota_rejection_falls_back_without_provider(monkeypatch):
    import openai

    from server.services.voice import VoiceService

    reject = RejectGovernor()
    monkeypatch.setattr(llm_call_guard, "get_governor", lambda: reject)

    def _must_not_construct(**kwargs):
        raise AssertionError("provider must not be constructed after quota rejection")

    monkeypatch.setattr(openai, "OpenAI", _must_not_construct)

    svc = VoiceService()
    svc.chat_api_key = "k"
    result = await svc.render_voice_reply("text", scene="gaokao")
    assert result == "text"
    assert reject.attempts == 1
