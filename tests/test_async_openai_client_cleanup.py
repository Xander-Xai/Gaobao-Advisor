"""Regression tests: provider clients must be closed in memory and voice paths."""

from __future__ import annotations

import types

import pytest

from server.services import llm_call_guard
from server.services.llm_governor import Lease


class _SpyGovernor:
    def __init__(self) -> None:
        self.acquires: list[tuple[str, str]] = []
        self.settles = 0
        self.releases = 0

    def acquire(self, provider, *, model="", operation="chat", estimated_input_tokens=0, reserved_output_tokens=None):
        self.acquires.append((provider, operation))
        return Lease(provider, model, operation, "lease-test", 0, "local")

    def settle(self, lease, *, input_tokens=None, output_tokens=None):
        self.settles += 1
        lease.settled = True

    def release(self, lease):
        self.releases += 1
        lease.settled = True


def _response(content: str):
    return types.SimpleNamespace(
        choices=[types.SimpleNamespace(message=types.SimpleNamespace(content=content))],
        usage=None,
    )


class _Completions:
    def __init__(self, response=None, error: Exception | None = None) -> None:
        self._response = response
        self._error = error

    async def create(self, **kwargs):
        if self._error is not None:
            raise self._error
        return self._response


class _AsyncClient:
    def __init__(self, response=None, error: Exception | None = None) -> None:
        self.chat = types.SimpleNamespace(completions=_Completions(response, error))
        self.closed = False

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        self.closed = True
        return False


class _SyncCompletions:
    def __init__(self, response=None, error: Exception | None = None) -> None:
        self._response = response
        self._error = error

    def create(self, **kwargs):
        if self._error is not None:
            raise self._error
        return self._response


class _SyncClient:
    def __init__(self, response=None, error: Exception | None = None) -> None:
        self.chat = types.SimpleNamespace(completions=_SyncCompletions(response, error))
        self.closed = 0

    def close(self) -> None:
        self.closed += 1


@pytest.fixture
def _spy_governor(monkeypatch):
    spy = _SpyGovernor()
    monkeypatch.setattr(llm_call_guard, "get_governor", lambda: spy)
    return spy


@pytest.mark.asyncio
async def test_memory_summarizer_closes_async_client_on_success(monkeypatch, _spy_governor):
    import openai

    from server.agent.memory_manager import DefaultMemoryManager

    client = _AsyncClient(response=_response("summary"))
    monkeypatch.setattr(
        "config.loader.load_llm_config",
        lambda: {"api_key": "fake-key", "base_url": "http://fake", "model": "fake-model"},
    )
    monkeypatch.setattr(openai, "AsyncOpenAI", lambda **kwargs: client)

    manager = DefaultMemoryManager()
    text = await manager._default_llm_summarize([{"role": "user", "content": "hello"}])

    assert text == "summary"
    assert client.closed is True


@pytest.mark.asyncio
async def test_memory_summarizer_closes_async_client_on_exception(monkeypatch, _spy_governor):
    import openai

    from server.agent.memory_manager import DefaultMemoryManager

    client = _AsyncClient(error=RuntimeError("provider failed"))
    monkeypatch.setattr(
        "config.loader.load_llm_config",
        lambda: {"api_key": "fake-key", "base_url": "http://fake", "model": "fake-model"},
    )
    monkeypatch.setattr(openai, "AsyncOpenAI", lambda **kwargs: client)

    manager = DefaultMemoryManager()
    with pytest.raises(RuntimeError, match="provider failed"):
        await manager._default_llm_summarize([{"role": "user", "content": "hello"}])

    assert client.closed is True


@pytest.mark.asyncio
async def test_voice_render_closes_sync_client_on_success(monkeypatch, _spy_governor):
    import openai

    from server.services.voice import VoiceService

    client = _SyncClient(response=_response(" oral reply "))
    monkeypatch.setenv("DASHSCOPE_CHAT_API_KEY", "fake-key")
    monkeypatch.setattr(openai, "OpenAI", lambda **kwargs: client)

    service = VoiceService()
    result = await service.render_voice_reply("planning conclusion", scene="gaokao")

    assert result == "oral reply"
    assert client.closed == 1


@pytest.mark.asyncio
async def test_voice_render_closes_sync_client_on_exception(monkeypatch, _spy_governor):
    import openai

    from server.services.voice import VoiceService

    client = _SyncClient(error=RuntimeError("provider failed"))
    monkeypatch.setenv("DASHSCOPE_CHAT_API_KEY", "fake-key")
    monkeypatch.setattr(openai, "OpenAI", lambda **kwargs: client)

    service = VoiceService()
    result = await service.render_voice_reply("planning conclusion", scene="gaokao")

    assert result == "planning conclusion"
    assert client.closed == 1
