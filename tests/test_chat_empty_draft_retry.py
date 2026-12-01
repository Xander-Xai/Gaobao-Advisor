"""A provider that returns an empty stream gets the bounded retry budget."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from server.graph.nodes import llm_node


class _EmptyStream:
    def __aiter__(self):
        return self

    async def __anext__(self):
        raise StopAsyncIteration


class _ContentStream:
    def __init__(self, text: str) -> None:
        self._text = text
        self._sent = False

    def __aiter__(self):
        return self

    async def __anext__(self):
        if self._sent:
            raise StopAsyncIteration
        self._sent = True
        return SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content=self._text))])


class _Completions:
    def __init__(self) -> None:
        self.calls = 0

    async def create(self, **kwargs):
        self.calls += 1
        if self.calls == 1:
            return _EmptyStream()
        return _ContentStream("有依据的回答")


class _Client:
    def __init__(self) -> None:
        self.chat = SimpleNamespace(completions=_Completions())

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return None


@pytest.mark.asyncio
async def test_empty_draft_is_retried_once(monkeypatch: pytest.MonkeyPatch) -> None:
    client = _Client()
    monkeypatch.setattr(llm_node, "AsyncOpenAI", lambda **kwargs: client)
    monkeypatch.setattr(llm_node, "BASE_DELAY", 0)
    monkeypatch.setattr(llm_node, "_get_config", lambda: {"api_key": "sk-test", "model": "fake"})
    monkeypatch.setattr(llm_node, "_load_memory_for_session", lambda session_id: [])

    answer, degraded = await llm_node.generate_chat_candidate(
        {"session_id": "test-empty", "knowledge_query": True, "template_reply": "证据模板"}
    )

    assert (answer, degraded) == ("有依据的回答", False)
    assert client.chat.completions.calls == 2


@pytest.mark.asyncio
async def test_persistent_empty_draft_uses_grounded_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    class _AlwaysEmpty(_Completions):
        async def create(self, **kwargs):
            self.calls += 1
            return _EmptyStream()

    client = _Client()
    client.chat.completions = _AlwaysEmpty()
    monkeypatch.setattr(llm_node, "AsyncOpenAI", lambda **kwargs: client)
    monkeypatch.setattr(llm_node, "BASE_DELAY", 0)
    monkeypatch.setattr(llm_node, "_get_config", lambda: {"api_key": "sk-test", "model": "fake"})
    monkeypatch.setattr(llm_node, "_load_memory_for_session", lambda session_id: [])

    answer, degraded = await llm_node.generate_chat_candidate(
        {"session_id": "test-empty", "knowledge_query": True, "template_reply": "证据模板"}
    )

    assert (answer, degraded) == ("证据模板", True)
    assert client.chat.completions.calls == llm_node.MAX_RETRIES + 1
