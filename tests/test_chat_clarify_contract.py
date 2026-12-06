"""Formal-chat CLARIFY contract.

The routing layer must not assume ``profile_complete=True``. When the
consultation graph actually asks a follow-up because fact-critical slots are
missing, the turn's effective route is CLARIFY; once the slots are present the
same message proceeds without a follow-up.
"""

import json

import pytest
from httpx import ASGITransport, AsyncClient

from server.agent.research_routing import CLARIFY, PERSONALIZED_GRAPH
from server.graph.graph import _profile_has_data
from server.graph.nodes.check import profile_check_node
from server.main import app


def _parse_events(body: str) -> list[dict]:
    return [json.loads(line[len("data: ") :]) for line in body.split("\n") if line.startswith("data: ")]


def _stub_graph(result: dict):
    class _Graph:
        def invoke(self, state):
            return {**state, **result}

    return _Graph()


def _install_common_stubs(monkeypatch):
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.setattr(
        "server.routes.chat.memory_node",
        lambda state: {**state, "trace": [*state.get("trace", []), {"node": "memory_update", "event": "persisted"}]},
    )
    monkeypatch.setattr("server.routes.chat.feedback_node", lambda state: {})


@pytest.mark.asyncio
async def test_formal_chat_emits_clarify_when_graph_asks_followup(monkeypatch):
    _install_common_stubs(monkeypatch)
    monkeypatch.setattr(
        "server.routes.chat.get_advisor_graph",
        lambda: _stub_graph(
            {
                "reply": "请问您的高考分数是多少分？",
                "missing_fields": ["score_rank", "subject"],
                "knowledge_query": False,
                "trace": [{"node": "slot_extract"}, {"node": "question_generate"}],
            }
        ),
    )
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(
            "/api/v1/chat",
            json={"session_id": "clarify-001", "scene": "gaokao", "message": "你好，我想了解一下"},
        )
    done = [e for e in _parse_events(response.text) if e.get("type") == "done"]
    assert done and done[-1]["route"] == CLARIFY


@pytest.mark.asyncio
async def test_formal_chat_does_not_clarify_when_profile_sufficient(monkeypatch):
    _install_common_stubs(monkeypatch)
    monkeypatch.setattr(
        "server.routes.chat.get_advisor_graph",
        lambda: _stub_graph(
            {
                "reply": "基于你的分数，示例省的合成院校如下。",
                "missing_fields": [],
                "knowledge_query": False,
                "trace": [{"node": "data_query"}, {"node": "render_reply"}],
            }
        ),
    )
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(
            "/api/v1/chat",
            json={"session_id": "clarify-002", "scene": "gaokao", "message": "你好，我想了解一下"},
        )
    done = [e for e in _parse_events(response.text) if e.get("type") == "done"]
    assert done and done[-1]["route"] == PERSONALIZED_GRAPH


def test_gaokao_fact_query_requires_only_fact_critical_slots():
    # province + score + subject is enough to run a structured fact query;
    # a missing interest preference must not force a clarification.
    state = {"scene": "gaokao", "slots": {"province": "河北", "score_rank": "600分", "subject": "物理"}}
    checked = profile_check_node(state)
    assert checked["missing_fields"] == []
    assert _profile_has_data({**state, **checked}) == "complete"


def test_knowledge_query_not_clarified_with_empty_profile(monkeypatch):
    monkeypatch.setenv("APP_ENV", "test")
    state = {"scene": "gaokao", "slots": {}, "knowledge_query": True}
    checked = profile_check_node(state)
    assert checked["missing_fields"], "profile is genuinely empty"
    # A policy/knowledge question is answerable from the corpus, so it must not
    # be turned into a profile-collection question.
    assert _profile_has_data({**state, **checked}) == "complete"
