"""Contract tests for the seven-path routing policy and the versioned prompt.

These lock two real behaviours that were previously implicit:
1. The classifier labels all seven paths and the chat turn exposes the effective
   path (state/trace + final SSE event) instead of discarding six of them.
2. The repo-root ``system_prompt.md`` is actually loaded and versioned, with an
   observable fallback when the file is missing.
"""

import json

import pytest
from httpx import ASGITransport, AsyncClient

from server.agent.research_routing import (
    CLARIFY,
    DETERMINISTIC_STAT,
    DYNAMIC_RESEARCH,
    PERSONALIZED_GRAPH,
    POLICY_RAG,
    REFUSE,
    SQL_FACT,
    classify_request,
)
from server.main import app


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ("2024年某大学最低分是多少分", SQL_FACT),
        ("平行志愿的投档规则是什么", POLICY_RAG),
        ("统计各校录取分数分布", DETERMINISTIC_STAT),
        ("请比较北京大学和清华大学并制定志愿方案", DYNAMIC_RESEARCH),
        ("你好，我想了解一下", PERSONALIZED_GRAPH),
    ],
)
def test_classifier_maps_all_paths(message, expected):
    assert classify_request(message).path == expected


def test_classifier_refuse_and_clarify_are_reachable():
    assert classify_request("平行志愿有哪些规定", rag_evidence=False).path == REFUSE
    assert classify_request("你好，我想了解一下", profile_complete=False).path == CLARIFY


def test_managed_research_hint_matches_classifier():
    from server.routes.chat import requires_managed_admissions_research

    for message in (
        "请比较北京大学和清华大学，结合专业约束制定志愿方案",
        "帮我分析多所院校并筛选符合选科的专业",
        "给我一个冲稳保选校规划",
    ):
        assert requires_managed_admissions_research(message) == (
            classify_request(message, is_research_request=None).path == DYNAMIC_RESEARCH
        )
    for message in ("河北考生600分物理类想学计算机", "请解释什么是平行志愿", "比较这两个分数的差距"):
        assert requires_managed_admissions_research(message) == (
            classify_request(message, is_research_request=None).path == DYNAMIC_RESEARCH
        )


def test_system_prompt_is_loaded_and_versioned():
    from server.graph.nodes import llm_node

    prompt = llm_node._load_system_prompt()
    assert prompt != llm_node.SYSTEM_PROMPT_FALLBACK
    assert "录取概率" in prompt
    assert llm_node.SYSTEM_PROMPT_VERSION not in {"unknown", "fallback", "unversioned"}


def test_system_prompt_falls_back_when_missing(monkeypatch, tmp_path):
    from server.graph.nodes import llm_node

    monkeypatch.setattr(llm_node, "SYSTEM_PROMPT_PATH", str(tmp_path / "missing.md"))
    assert llm_node._load_system_prompt() == llm_node.SYSTEM_PROMPT_FALLBACK
    assert llm_node.SYSTEM_PROMPT_VERSION == "fallback"


def _parse_events(body: str) -> list[dict]:
    return [json.loads(line[len("data: ") :]) for line in body.split("\n") if line.startswith("data: ")]


@pytest.mark.asyncio
async def test_research_turn_reports_route_in_done_event(monkeypatch):
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("GAOBAO_RUNTIME_PROFILE", "standard")
    monkeypatch.setenv("ADMISSIONS_RESEARCH_ENABLED", "false")
    monkeypatch.setattr(
        "server.routes.chat.get_advisor_graph",
        lambda: pytest.fail("research route must bypass the consultation graph"),
    )
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(
            "/api/v1/chat",
            json={
                "session_id": "route-research-001",
                "scene": "gaokao",
                "message": "请比较北京大学和清华大学，结合专业约束制定志愿方案",
            },
        )
    events = _parse_events(response.text)
    done = [e for e in events if e.get("type") == "done"]
    assert done, "expected a done event"
    assert done[-1]["route"] == DYNAMIC_RESEARCH


@pytest.mark.asyncio
async def test_consultation_turn_reports_route_and_metric(monkeypatch):
    from server.metrics import CHAT_ROUTE

    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.delenv("LLM_API_KEY", raising=False)

    class _Graph:
        def invoke(self, state):
            return {
                **state,
                "reply": "确定性模板答复",
                "template_reply": "确定性模板答复",
                "reply_source": "template",
                "knowledge_query": False,
            }

    monkeypatch.setattr("server.routes.chat.get_advisor_graph", lambda: _Graph())
    monkeypatch.setattr(
        "server.routes.chat.memory_node",
        lambda state: {**state, "trace": [*state.get("trace", []), {"node": "memory_update", "event": "persisted"}]},
    )
    monkeypatch.setattr("server.routes.chat.feedback_node", lambda state: {})

    before = CHAT_ROUTE.labels(path=PERSONALIZED_GRAPH)._value.get()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(
            "/api/v1/chat",
            json={"session_id": "route-consult-001", "scene": "gaokao", "message": "你好，我想了解一下"},
        )
    events = _parse_events(response.text)
    done = [e for e in events if e.get("type") == "done"]
    assert done and done[-1]["route"] == PERSONALIZED_GRAPH
    assert CHAT_ROUTE.labels(path=PERSONALIZED_GRAPH)._value.get() == before + 1


def test_missing_rag_does_not_refuse_structured_fact_query():
    """An empty RAG result must not kill a SQL-backed fact query."""
    from server.agent.research_routing import REFUSE, classify_request

    route = classify_request("示例省·甲 物理类 580分 能上哪些大学", rag_evidence=False)
    assert route.path != REFUSE
    # A policy question with no evidence still refuses.
    assert classify_request("平行志愿有哪些规定", rag_evidence=False).path == REFUSE


def test_knowledge_phrasings_route_to_corpus_not_clarify():
    """Common policy/career phrasings must be answerable without profile slots."""
    from server.graph.nodes.intent import intent_detect_node

    for message in (
        "临床医学要读几年",
        "师范生怎么当老师",
        "考公务员哪些专业合适",
        "怎么选择大学所在的城市",
    ):
        out = intent_detect_node({"input_text": message, "scene": "general"})
        assert out["knowledge_query"] is True, message


def test_major_name_in_fact_query_does_not_become_policy_refuse():
    """A fact query mentioning a major must not be reclassified as policy."""
    from server.agent.research_routing import REFUSE, classify_request
    from server.graph.nodes.intent import intent_detect_node

    message = "2024年临床医学录取分数线是多少"
    assert intent_detect_node({"input_text": message, "scene": "general"})["knowledge_query"] is False
    assert classify_request(message, rag_evidence=False).path != REFUSE


def test_sql_evidence_does_not_suppress_policy_evidence_gate():
    from server.routes.chat import _policy_evidence_missing, _sql_evidence_present

    sql_state = {"data_query_results": {"match_schools": [{"school_name": "x"}]}}
    assert _sql_evidence_present(sql_state)
    assert not _sql_evidence_present({"data_query_results": {}})
    assert not _sql_evidence_present({"data_query_results": {"error": "boom"}})

    policy_state = {**sql_state, "knowledge_query": True, "rag_evidence": False}
    assert _policy_evidence_missing(policy_state)
    assert not _policy_evidence_missing({**policy_state, "rag_evidence": True})
    assert not _policy_evidence_missing({**sql_state, "knowledge_query": False, "rag_evidence": False})
