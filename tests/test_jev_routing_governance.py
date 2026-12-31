"""Governance, fail-closed and source-accuracy tests for Jev semantic routing."""

from __future__ import annotations

import json

import httpx
import pytest

from server.agent import jev_routing
from server.agent.jev_routing import (
    RoutingDecision,
    classify_chat_request,
    reconcile_post_graph_decision,
    reset_jev_circuit_breaker,
)
from server.agent.research_routing import (
    DYNAMIC_RESEARCH,
    PERSONALIZED_GRAPH,
    POLICY_RAG,
    REFUSE,
    Route,
    classify_request,
)
from server.agent.task_budget import TaskBudget, TaskBudgetLimits, use_task_budget
from server.services.llm_governor import Lease, LLMQuotaExceeded

AMBIGUOUS = "比较两所学校在平行志愿中的录取规则"
JEV_ENDPOINT = "https://api.typesafe.ai/v1/systemone"


class SpyGovernor:
    def __init__(self) -> None:
        self.acquires: list[tuple[str, str, str]] = []
        self.settles: list[tuple[int | None, int | None]] = []
        self.releases = 0

    def acquire(self, provider, *, model="", operation="chat", estimated_input_tokens=0, reserved_output_tokens=None):
        self.acquires.append((provider, model, operation))
        return Lease(provider, model, operation, "lease-spy", 0, "local")

    def settle(self, lease, *, input_tokens=None, output_tokens=None):
        self.settles.append((input_tokens, output_tokens))
        lease.settled = True

    def release(self, lease):
        self.releases += 1
        lease.settled = True


class RejectGovernor:
    def acquire(self, provider, **kwargs):
        raise LLMQuotaExceeded("rpm", provider=provider)

    def settle(self, lease, **kwargs):  # pragma: no cover - never reached
        raise AssertionError("settle must not run when admission is refused")

    def release(self, lease, **kwargs):  # pragma: no cover - never reached
        raise AssertionError("release must not run when admission is refused")


def _answer(
    choice: str = POLICY_RAG,
    confidence: float = 0.93,
    fit: float = 0.91,
    clarity: float = 2.0,
) -> dict:
    return {
        "model": "jev-1.16.0",
        "answers": {
            "route": {
                "type": "choice",
                "choice": choice,
                "confidence": confidence,
                "probabilities": {choice: confidence},
            },
            "fits_route": {"type": "noul", "noul": fit},
            "clarity": {"type": "score", "score": clarity, "confidence": 0.9, "legend": {}, "probabilities": {}},
        },
        "usage": {"input_tokens": 42, "output_tokens": 8},
    }


def _enable_jev(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GAOBAO_ROUTING_JEV_ENABLED", "true")
    monkeypatch.setenv("TYPESAFE_API_KEY", "test-typesafe-key")
    monkeypatch.setenv("GAOBAO_RUNTIME_PROFILE", "standard")


def _transport(calls: list[httpx.Request], payload: dict | None = None) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(200, json=payload if payload is not None else _answer())

    return httpx.MockTransport(handler)


@pytest.fixture(autouse=True)
def _clean_state(monkeypatch: pytest.MonkeyPatch):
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


@pytest.mark.asyncio
async def test_jev_call_goes_through_governor_and_settles_usage(monkeypatch: pytest.MonkeyPatch):
    _enable_jev(monkeypatch)
    spy = SpyGovernor()
    monkeypatch.setattr("server.services.llm_call_guard.get_governor", lambda: spy)
    calls: list[httpx.Request] = []

    decision = await classify_chat_request(AMBIGUOUS, transport=_transport(calls))

    assert decision.source == "jev"
    assert spy.acquires == [("typesafe", "jev-1.16.0", "chat_routing")]
    assert spy.settles == [(42, 8)]
    assert len(calls) == 1


@pytest.mark.asyncio
async def test_jev_quota_rejection_skips_http_provider(monkeypatch: pytest.MonkeyPatch):
    _enable_jev(monkeypatch)
    reject = RejectGovernor()
    monkeypatch.setattr("server.services.llm_call_guard.get_governor", lambda: reject)
    calls: list[httpx.Request] = []

    decision = await classify_chat_request(AMBIGUOUS, transport=_transport(calls))

    assert decision.source == "jev_fallback"
    assert decision.route == classify_request(AMBIGUOUS)
    assert calls == []


@pytest.mark.asyncio
async def test_jev_respects_exhausted_task_budget(monkeypatch: pytest.MonkeyPatch):
    _enable_jev(monkeypatch)
    calls: list[httpx.Request] = []
    limits = TaskBudgetLimits(max_model_calls=0, max_total_tokens=1000, deadline_seconds=60.0)
    budget = TaskBudget(limits)

    with use_task_budget(budget):
        decision = await classify_chat_request(AMBIGUOUS, transport=_transport(calls))

    assert decision.source == "jev_fallback"
    assert decision.route == classify_request(AMBIGUOUS)
    assert calls == []


@pytest.mark.asyncio
async def test_malformed_json_falls_back(monkeypatch: pytest.MonkeyPatch):
    _enable_jev(monkeypatch)

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="not json")

    decision = await classify_chat_request(AMBIGUOUS, transport=httpx.MockTransport(handler))
    assert decision.source == "jev_fallback"
    assert decision.route == classify_request(AMBIGUOUS)


@pytest.mark.parametrize(
    ("payload", "expected_source"),
    [
        ({}, "jev_fallback"),
        ({"answers": {}}, "jev_fallback"),
        (
            {
                "answers": {
                    "route": {"type": "choice", "choice": POLICY_RAG, "confidence": True},
                    "fits_route": {"type": "noul", "noul": 0.9},
                    "clarity": {"type": "score", "score": 2.0},
                }
            },
            "jev_fallback",
        ),
        (
            {
                "answers": {
                    "route": {"type": "choice", "choice": POLICY_RAG, "confidence": 0.9},
                    "fits_route": {"type": "noul", "noul": 0.9},
                    "clarity": {"type": "score", "score": 2.0},
                },
                "model": "jev-1.16.0",
                "usage": {"input_tokens": 1, "output_tokens": 1},
            },
            "jev",
        ),
    ],
)
@pytest.mark.asyncio
async def test_response_shapes_fail_closed_or_accept(
    monkeypatch: pytest.MonkeyPatch, payload: dict, expected_source: str
):
    _enable_jev(monkeypatch)
    calls: list[httpx.Request] = []
    decision = await classify_chat_request(AMBIGUOUS, transport=_transport(calls, payload))
    assert decision.source == expected_source
    if expected_source == "jev_fallback":
        assert decision.route == classify_request(AMBIGUOUS)
    else:
        assert decision.route.path == POLICY_RAG


@pytest.mark.asyncio
async def test_unknown_choice_opens_breaker_as_invalid_response(monkeypatch: pytest.MonkeyPatch):
    _enable_jev(monkeypatch)
    calls: list[httpx.Request] = []
    transport = _transport(calls, _answer(choice="NOT_A_ROUTE"))
    for _ in range(3):
        decision = await classify_chat_request(AMBIGUOUS, transport=transport)
        assert decision.source == "jev_fallback"
    assert len(calls) == 3
    decision = await classify_chat_request(AMBIGUOUS, transport=transport)
    assert decision.source == "jev_fallback"
    assert len(calls) == 3


@pytest.mark.asyncio
async def test_breaker_success_resets_consecutive_failures(monkeypatch: pytest.MonkeyPatch):
    _enable_jev(monkeypatch)
    calls: list[httpx.Request] = []
    statuses = iter([500, 500, 200, 500, 500, 200])

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        status = next(statuses)
        if status == 500:
            return httpx.Response(500, json={"error": "boom"})
        return httpx.Response(200, json=_answer())

    transport = httpx.MockTransport(handler)
    expected = ["jev_fallback", "jev_fallback", "jev", "jev_fallback", "jev_fallback", "jev"]
    for source in expected:
        decision = await classify_chat_request(AMBIGUOUS, transport=transport)
        assert decision.source == source
    assert len(calls) == 6


def test_env_mapping_industrial_disables_jev():
    assert (
        jev_routing.jev_routing_enabled(
            {
                "GAOBAO_ROUTING_JEV_ENABLED": "true",
                "TYPESAFE_API_KEY": "key",
                "GAOBAO_RUNTIME_PROFILE": "industrial",
            }
        )
        is False
    )


@pytest.mark.asyncio
async def test_explicit_research_override_skips_jev(monkeypatch: pytest.MonkeyPatch):
    _enable_jev(monkeypatch)
    calls: list[httpx.Request] = []
    decision = await classify_chat_request(
        "随便聊聊",
        is_research_request=True,
        transport=_transport(calls),
    )
    assert decision.source == "deterministic"
    assert decision.route.path == DYNAMIC_RESEARCH
    assert calls == []


@pytest.mark.asyncio
async def test_env_threshold_and_model_are_applied(monkeypatch: pytest.MonkeyPatch):
    _enable_jev(monkeypatch)
    monkeypatch.setenv("GAOBAO_ROUTING_JEV_MIN_CONFIDENCE", "0.99")
    monkeypatch.setenv("GAOBAO_ROUTING_JEV_MODEL", "jev-latest")
    calls: list[httpx.Request] = []

    decision = await classify_chat_request(AMBIGUOUS, transport=_transport(calls, _answer(confidence=0.93)))

    assert decision.source == "jev_fallback"
    body = json.loads(calls[0].content)
    assert body["model"] == "jev-latest"


@pytest.mark.asyncio
async def test_scene_is_bounded_to_known_values(monkeypatch: pytest.MonkeyPatch):
    _enable_jev(monkeypatch)
    calls: list[httpx.Request] = []
    decision = await classify_chat_request(AMBIGUOUS, scene="x" * 500, transport=_transport(calls))
    assert decision.source == "jev"
    body = json.loads(calls[0].content)
    assert body["state"]["scene"] == "general"


@pytest.mark.asyncio
async def test_semantic_exception_falls_back(monkeypatch: pytest.MonkeyPatch):
    _enable_jev(monkeypatch)

    async def boom(*args, **kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr(jev_routing, "classify_request_semantic", boom)
    decision = await classify_chat_request(AMBIGUOUS)
    assert decision.source == "jev_fallback"
    assert decision.route == classify_request(AMBIGUOUS)


def test_reconcile_post_graph_decision_source():
    semantic_policy = RoutingDecision(Route(POLICY_RAG, "jev"), "jev")
    refused = reconcile_post_graph_decision(
        Route(REFUSE, "det"), semantic_policy, knowledge_query=False, rag_evidence=True
    )
    assert refused.route.path == REFUSE
    assert refused.source == "jev_fallback"

    accepted = reconcile_post_graph_decision(
        Route(PERSONALIZED_GRAPH, "det"), semantic_policy, knowledge_query=False, rag_evidence=True
    )
    assert accepted.route.path == POLICY_RAG
    assert accepted.source == "jev"

    no_evidence = reconcile_post_graph_decision(
        Route(PERSONALIZED_GRAPH, "det"), semantic_policy, knowledge_query=True, rag_evidence=False
    )
    assert no_evidence.route.path == REFUSE
    assert no_evidence.source == "jev_fallback"

    downgraded = reconcile_post_graph_decision(
        Route(PERSONALIZED_GRAPH, "det"),
        RoutingDecision(Route(DYNAMIC_RESEARCH, "jev"), "jev"),
        knowledge_query=False,
        rag_evidence=True,
    )
    assert downgraded.route.path == PERSONALIZED_GRAPH
    assert downgraded.source == "jev_fallback"


@pytest.mark.asyncio
async def test_chat_sse_downgrades_route_source_when_semantic_route_rejected(monkeypatch: pytest.MonkeyPatch):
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
                "rag_evidence": False,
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
            json={"session_id": "jev-route-reject-001", "scene": "gaokao", "message": AMBIGUOUS},
        )
    events = [json.loads(line[len("data: ") :]) for line in response.text.split("\n") if line.startswith("data: ")]
    done = [event for event in events if event.get("type") == "done"]
    assert done and done[-1]["route"] == REFUSE
    assert done[-1]["route_source"] == "jev_fallback"
