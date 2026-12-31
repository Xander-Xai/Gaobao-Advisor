"""Tests for the optional fail-closed TypeSafe Jev semantic routing layer."""

from __future__ import annotations

import json

import httpx
import pytest

from server.agent import jev_routing
from server.agent.jev_routing import (
    RoutingDecision,
    classify_chat_request,
    reconcile_post_graph_route,
    reset_jev_circuit_breaker,
)
from server.agent.research_routing import (
    CLARIFY,
    DETERMINISTIC_STAT,
    DYNAMIC_RESEARCH,
    PERSONALIZED_GRAPH,
    POLICY_RAG,
    REFUSE,
    SQL_FACT,
    Route,
    classify_request,
)

AMBIGUOUS_POLICY = "比较两所学校在平行志愿中的录取规则"
JEV_ENDPOINT = "https://api.typesafe.ai/v1/systemone"


def _enable_jev(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GAOBAO_ROUTING_JEV_ENABLED", "true")
    monkeypatch.setenv("TYPESAFE_API_KEY", "test-typesafe-key")


def _answer(
    choice: str = POLICY_RAG,
    confidence: float = 0.93,
    fit: float = 0.91,
    clarity: float = 2.0,
    model: str = "jev-1.16.0",
) -> dict:
    return {
        "model": model,
        "answers": {
            "route": {
                "type": "choice",
                "choice": choice,
                "confidence": confidence,
                "probabilities": {choice: confidence},
            },
            "fits_route": {"type": "noul", "noul": fit},
            "clarity": {
                "type": "score",
                "score": clarity,
                "confidence": 0.9,
                "legend": {},
                "probabilities": {},
            },
        },
        "usage": {"input_tokens": 42, "output_tokens": 8},
    }


def _mock_transport(
    calls: list[httpx.Request],
    *,
    payload: dict | None = None,
    status: int = 200,
    exc: Exception | None = None,
) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        if exc is not None:
            raise exc
        return httpx.Response(status, json=payload if payload is not None else _answer())

    return httpx.MockTransport(handler)


@pytest.fixture(autouse=True)
def _clean_jev_state(monkeypatch: pytest.MonkeyPatch):
    reset_jev_circuit_breaker()
    for name in (
        "GAOBAO_ROUTING_JEV_ENABLED",
        "TYPESAFE_API_KEY",
        "GAOBAO_ROUTING_JEV_MODEL",
        "GAOBAO_ROUTING_JEV_TIMEOUT_SECONDS",
        "GAOBAO_ROUTING_JEV_MIN_CONFIDENCE",
        "GAOBAO_ROUTING_JEV_MIN_FIT",
        "GAOBAO_ROUTING_JEV_MIN_CLARITY",
    ):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("GAOBAO_RUNTIME_PROFILE", "standard")
    yield
    reset_jev_circuit_breaker()


def _parse_events(body: str) -> list[dict]:
    return [json.loads(line[len("data: ") :]) for line in body.split("\n") if line.startswith("data: ")]


@pytest.mark.asyncio
async def test_no_api_key_keeps_deterministic_route():
    calls: list[httpx.Request] = []
    decision = await classify_chat_request(AMBIGUOUS_POLICY, transport=_mock_transport(calls))
    assert decision.source == "deterministic"
    assert decision.route == classify_request(AMBIGUOUS_POLICY)
    assert calls == []


@pytest.mark.asyncio
async def test_jev_enabled_by_default_when_api_key_configured(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("TYPESAFE_API_KEY", "test-typesafe-key")
    calls: list[httpx.Request] = []
    decision = await classify_chat_request(
        "2024年某大学最低分是多少分",
        transport=_mock_transport(calls, payload=_answer(choice=SQL_FACT)),
    )
    assert decision.source == "jev"
    assert decision.route.path == SQL_FACT
    assert len(calls) == 1


@pytest.mark.asyncio
async def test_explicit_false_disables_jev_even_with_key(monkeypatch: pytest.MonkeyPatch):
    _enable_jev(monkeypatch)
    monkeypatch.setenv("GAOBAO_ROUTING_JEV_ENABLED", "false")
    calls: list[httpx.Request] = []
    decision = await classify_chat_request(AMBIGUOUS_POLICY, transport=_mock_transport(calls))
    assert decision.source == "deterministic"
    assert calls == []


@pytest.mark.asyncio
async def test_ambiguous_message_calls_jev_once_and_accepts_gated_choice(monkeypatch: pytest.MonkeyPatch):
    _enable_jev(monkeypatch)
    calls: list[httpx.Request] = []
    payload = _answer(choice=POLICY_RAG, confidence=0.93, fit=0.91, clarity=2.0)
    decision = await classify_chat_request(
        AMBIGUOUS_POLICY,
        scene="gaokao",
        transport=_mock_transport(calls, payload=payload),
    )
    assert decision.source == "jev"
    assert decision.route.path == POLICY_RAG
    assert len(calls) == 1
    request = calls[0]
    assert str(request.url) == JEV_ENDPOINT
    assert request.headers["authorization"] == "Bearer test-typesafe-key"
    body = json.loads(request.content)
    assert body["model"] == "jev-1.16.0"
    assert body["state"] == {"message": AMBIGUOUS_POLICY, "scene": "gaokao"}
    assert set(body["questions"]) == {"route", "fits_route", "clarity"}
    criteria = body["questions"]["route"]["criteria"]
    assert {
        POLICY_RAG,
        DYNAMIC_RESEARCH,
        SQL_FACT,
        DETERMINISTIC_STAT,
        PERSONALIZED_GRAPH,
        "none",
    } <= set(criteria)
    serialized = json.dumps(body, ensure_ascii=False)
    assert "session_id" not in serialized
    assert "session_token" not in serialized
    assert "authorization" not in serialized.lower()


@pytest.mark.asyncio
async def test_non_ambiguous_message_also_uses_jev_when_enabled(monkeypatch: pytest.MonkeyPatch):
    _enable_jev(monkeypatch)
    calls: list[httpx.Request] = []
    decision = await classify_chat_request(
        "2024年某大学最低分是多少分",
        transport=_mock_transport(calls, payload=_answer(choice=SQL_FACT)),
    )
    assert decision.source == "jev"
    assert decision.route.path == SQL_FACT
    assert len(calls) == 1


@pytest.mark.parametrize(
    "payload_kwargs",
    [
        {"choice": "none"},
        {"choice": "NOT_A_ROUTE"},
        {"confidence": 0.5},
        {"fit": 0.2},
        {"clarity": 0.0},
    ],
)
@pytest.mark.asyncio
async def test_gate_rejections_fall_back_to_deterministic(
    monkeypatch: pytest.MonkeyPatch,
    payload_kwargs: dict,
):
    _enable_jev(monkeypatch)
    calls: list[httpx.Request] = []
    decision = await classify_chat_request(
        AMBIGUOUS_POLICY,
        transport=_mock_transport(calls, payload=_answer(**payload_kwargs)),
    )
    assert decision.source == "jev_fallback"
    assert decision.route == classify_request(AMBIGUOUS_POLICY)
    assert len(calls) == 1


@pytest.mark.asyncio
async def test_missing_key_disables_jev(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("GAOBAO_ROUTING_JEV_ENABLED", "true")
    calls: list[httpx.Request] = []
    decision = await classify_chat_request(AMBIGUOUS_POLICY, transport=_mock_transport(calls))
    assert decision.source == "deterministic"
    assert calls == []


@pytest.mark.asyncio
async def test_industrial_profile_disables_jev(monkeypatch: pytest.MonkeyPatch):
    _enable_jev(monkeypatch)
    monkeypatch.setenv("GAOBAO_RUNTIME_PROFILE", "industrial")
    calls: list[httpx.Request] = []
    decision = await classify_chat_request(AMBIGUOUS_POLICY, transport=_mock_transport(calls))
    assert decision.source == "deterministic"
    assert calls == []


@pytest.mark.asyncio
async def test_http_error_falls_back(monkeypatch: pytest.MonkeyPatch):
    _enable_jev(monkeypatch)
    calls: list[httpx.Request] = []
    decision = await classify_chat_request(
        AMBIGUOUS_POLICY,
        transport=_mock_transport(calls, status=500, payload={"error": "boom"}),
    )
    assert decision.source == "jev_fallback"
    assert decision.route == classify_request(AMBIGUOUS_POLICY)


@pytest.mark.asyncio
async def test_timeout_falls_back(monkeypatch: pytest.MonkeyPatch):
    _enable_jev(monkeypatch)
    calls: list[httpx.Request] = []
    exc = httpx.ReadTimeout("slow", request=httpx.Request("POST", JEV_ENDPOINT))
    decision = await classify_chat_request(AMBIGUOUS_POLICY, transport=_mock_transport(calls, exc=exc))
    assert decision.source == "jev_fallback"
    assert decision.route == classify_request(AMBIGUOUS_POLICY)


@pytest.mark.asyncio
async def test_circuit_breaker_stops_calls_after_three_failures(monkeypatch: pytest.MonkeyPatch):
    _enable_jev(monkeypatch)
    calls: list[httpx.Request] = []
    transport = _mock_transport(calls, status=503, payload={"error": "down"})
    for _ in range(3):
        decision = await classify_chat_request(AMBIGUOUS_POLICY, transport=transport)
        assert decision.source == "jev_fallback"
    assert len(calls) == 3
    decision = await classify_chat_request(AMBIGUOUS_POLICY, transport=transport)
    assert decision.source == "jev_fallback"
    assert len(calls) == 3


def test_reconcile_post_graph_hard_gates():
    semantic_policy = RoutingDecision(Route(POLICY_RAG, "jev"), "jev")
    assert (
        reconcile_post_graph_route(Route(REFUSE, "det"), semantic_policy, knowledge_query=True, rag_evidence=False).path
        == REFUSE
    )
    assert (
        reconcile_post_graph_route(
            Route(PERSONALIZED_GRAPH, "det"),
            semantic_policy,
            knowledge_query=False,
            rag_evidence=False,
        ).path
        == REFUSE
    )
    assert (
        reconcile_post_graph_route(
            Route(PERSONALIZED_GRAPH, "det"),
            semantic_policy,
            knowledge_query=False,
            rag_evidence=True,
        ).path
        == POLICY_RAG
    )
    assert (
        reconcile_post_graph_route(
            Route(DYNAMIC_RESEARCH, "det"),
            semantic_policy,
            knowledge_query=True,
            rag_evidence=True,
        ).path
        == POLICY_RAG
    )
    deterministic_only = RoutingDecision(Route(PERSONALIZED_GRAPH, "det"), "deterministic")
    assert (
        reconcile_post_graph_route(
            Route(SQL_FACT, "det"), deterministic_only, knowledge_query=False, rag_evidence=True
        ).path
        == SQL_FACT
    )
    assert (
        reconcile_post_graph_route(
            Route(CLARIFY, "det"),
            RoutingDecision(Route(SQL_FACT, "jev"), "jev"),
            knowledge_query=False,
            rag_evidence=True,
        ).path
        == CLARIFY
    )
    assert (
        reconcile_post_graph_route(
            Route(PERSONALIZED_GRAPH, "det"),
            RoutingDecision(Route(DYNAMIC_RESEARCH, "jev"), "jev"),
            knowledge_query=False,
            rag_evidence=True,
        ).path
        == PERSONALIZED_GRAPH
    )


@pytest.mark.asyncio
async def test_chat_sse_exposes_jev_source_and_metric(monkeypatch: pytest.MonkeyPatch):
    from httpx import ASGITransport, AsyncClient

    from server.main import app
    from server.metrics import CHAT_ROUTE_SOURCE

    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("ADMISSIONS_RESEARCH_ENABLED", "false")
    monkeypatch.setenv("GAOBAO_RUNTIME_PROFILE", "standard")

    async def fake_classify(message: str, *, scene: str | None = None):
        return RoutingDecision(Route(DYNAMIC_RESEARCH, "jev semantic route"), "jev")

    monkeypatch.setattr("server.routes.chat.classify_chat_request", fake_classify)
    monkeypatch.setattr(
        "server.routes.chat.get_advisor_graph",
        lambda: pytest.fail("research route must bypass the consultation graph"),
    )
    before = CHAT_ROUTE_SOURCE.labels(source="jev")._value.get()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(
            "/api/v1/chat",
            json={
                "session_id": "jev-route-research-001",
                "scene": "gaokao",
                "message": AMBIGUOUS_POLICY,
            },
        )
    events = _parse_events(response.text)
    done = [event for event in events if event.get("type") == "done"]
    assert done and done[-1]["route"] == DYNAMIC_RESEARCH
    assert done[-1]["route_source"] == "jev"
    assert CHAT_ROUTE_SOURCE.labels(source="jev")._value.get() == before + 1


@pytest.mark.asyncio
async def test_chat_post_graph_uses_semantic_route_for_ambiguous_policy(monkeypatch: pytest.MonkeyPatch):
    from httpx import ASGITransport, AsyncClient

    from server.main import app

    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("GAOBAO_RUNTIME_PROFILE", "standard")
    monkeypatch.delenv("LLM_API_KEY", raising=False)

    async def fake_classify(message: str, *, scene: str | None = None):
        return RoutingDecision(Route(POLICY_RAG, "jev semantic route"), "jev")

    class _Graph:
        def invoke(self, state):
            return {
                **state,
                "reply": "确定性模板答复",
                "template_reply": "确定性模板答复",
                "reply_source": "template",
                "knowledge_query": True,
                "rag_evidence": True,
            }

    monkeypatch.setattr("server.routes.chat.classify_chat_request", fake_classify)
    monkeypatch.setattr("server.routes.chat.get_advisor_graph", lambda: _Graph())
    monkeypatch.setattr(
        "server.routes.chat.memory_node",
        lambda state: {**state, "trace": [*state.get("trace", []), {"node": "memory_update", "event": "persisted"}]},
    )
    monkeypatch.setattr("server.routes.chat.feedback_node", lambda state: {})

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(
            "/api/v1/chat",
            json={
                "session_id": "jev-route-policy-001",
                "scene": "gaokao",
                "message": AMBIGUOUS_POLICY,
            },
        )
    events = _parse_events(response.text)
    done = [event for event in events if event.get("type") == "done"]
    assert done and done[-1]["route"] == POLICY_RAG
    assert done[-1]["route_source"] == "jev"


def test_jev_routing_defaults_on_when_key_is_present():
    assert jev_routing.jev_routing_enabled({}) is False
    assert jev_routing.jev_routing_enabled({"TYPESAFE_API_KEY": "key"}) is True
    assert jev_routing.jev_routing_enabled({"GAOBAO_ROUTING_JEV_ENABLED": "true", "TYPESAFE_API_KEY": "key"}) is True
    assert jev_routing.jev_routing_enabled({"GAOBAO_ROUTING_JEV_ENABLED": "false", "TYPESAFE_API_KEY": "key"}) is False
