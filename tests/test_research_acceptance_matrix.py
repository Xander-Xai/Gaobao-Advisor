"""Deterministic acceptance-scenario matrix for default-on managed research.

This module maps the 15 requested scenarios to checks that are valid without a
research model key, an authorized real admissions dataset or a pinned sandbox
image. Scenarios that require those prerequisites are marked strict xfail with
an explicit reason and are NOT claimed as passed. No scripted or mock model and
no fabricated business report is used. See
docs/validation/research-default-governance-20261204.md for the dated verdicts.
"""

import pytest

from server.agent.admissions_analysis_sandbox import _expected
from server.agent.admissions_research_taskrun import digest, render_aggregate_report, validate_spec
from server.agent.research_authorization import evaluate_auto_authorization
from server.agent.research_capability import research_gate
from server.agent.research_routing import (
    DETERMINISTIC_STAT,
    DYNAMIC_RESEARCH,
    PERSONALIZED_GRAPH,
    POLICY_RAG,
    SQL_FACT,
    classify_request,
)
from server.auth import create_session_token
from server.routes.chat import requires_managed_admissions_research
from tests.test_research_default_governance import _headers, _request
from tests.test_research_default_governance import research_env as _governance_research_env

research_env = _governance_research_env


def _valid_spec():
    return {
        "scope": _request()["scope"],
        "model_id": "openai:approved-model",
        "dataset_ref": "approved-catalog-v1",
        "image_id": "sha256:" + "a" * 64,
        "approval_ref": "approval-policy-2026-001",
    }


def _degraded_report_item():
    rows = [
        {
            "id": 17,
            "school_id": 101,
            "major_id": 42,
            "year": 2022,
            "min_score": 600,
            "max_score": 620,
            "min_rank": 12000,
        }
    ]
    analysis = _expected(rows, ("school_id", "year"))
    return {
        "run_id": "research_" + "a" * 32,
        "status": "NEEDS_REVIEW",
        "spec": {"scope": _request()["scope"], "dataset_ref": "approved-catalog-v1"},
        "spec_sha256": "abc",
        "result": {
            "status": "VERIFIED_PARTIAL_RESEARCH",
            "coverage": {"admission-history": [], "enrollment-plans": []},
            "evidence_sha256": digest({"admission-history": rows, "enrollment-plans": []}),
            "analysis": analysis,
            "analysis_sha256": digest(analysis),
            "admission_recommendation_verified": False,
            "spec_sha256": "abc",
        },
    }


def _blocked(*prerequisites):
    pytest.fail("BLOCKED offline; missing prerequisites: " + "; ".join(prerequisites))


def test_s01_ordinary_fact_query_does_not_trigger_research():
    route = classify_request("北京大学2024年最低分是多少")
    assert route.path == SQL_FACT
    assert route.path != DYNAMIC_RESEARCH


def test_s02_ordinary_policy_qa_does_not_trigger_research():
    route = classify_request("请解释平行志愿的投档规则")
    assert route.path == POLICY_RAG
    assert route.path != DYNAMIC_RESEARCH


def test_s03_fixed_statistics_prefer_deterministic_tools():
    route = classify_request("统计近三年录取分数的中位数")
    assert route.path == DETERMINISTIC_STAT
    assert route.path != DYNAMIC_RESEARCH


def test_s04_user_submits_explicit_complex_research():
    route = classify_request("请帮我处理一个请求", is_research_request=True)
    assert route.path == DYNAMIC_RESEARCH
    assert "explicit" in route.reason


def test_s05_system_recognizes_dynamic_research_intent():
    assert classify_request("请比较两所院校并结合专业约束制定志愿方案").path == DYNAMIC_RESEARCH
    assert classify_request("普通咨询问题").path == PERSONALIZED_GRAPH


def test_s06_low_risk_research_auto_authorized_with_audit(admin_client, research_env):
    created = admin_client.post("/api/v1/chat/research-runs", json=_request(), headers=_headers())
    assert created.status_code == 201, created.text
    item = created.json()
    assert item["status"] == "APPROVED"
    assert item["approved_by"] == "auto_policy:v1"

    audit = admin_client.get(
        f"/api/v1/chat/research-runs/{item['run_id']}/authorization-audit",
        params={"session_id": "session-owner-1234"},
        headers=_headers(),
    )
    assert audit.status_code == 200, audit.text
    assert audit.json()[0]["decision"] == "AUTO_AUTHORIZED"
    assert audit.json()[0]["actor"] == "auto_policy:v1"


def test_s07_high_risk_research_enters_human_approval(admin_client, research_env, monkeypatch):
    monkeypatch.setenv("ENABLE_OUTBOUND_FETCH", "true")
    created = admin_client.post("/api/v1/chat/research-runs", json=_request(), headers=_headers())
    assert created.status_code == 201, created.text
    item = created.json()
    assert item["status"] == "PENDING_APPROVAL"

    audit = admin_client.get(
        f"/api/v1/chat/research-runs/{item['run_id']}/authorization-audit",
        params={"session_id": "session-owner-1234"},
        headers=_headers(),
    )
    assert audit.json()[0]["decision"] == "HUMAN_APPROVAL_REQUIRED"
    assert "outbound_fetch_enabled" in audit.json()[0]["reasons"]


def test_s08_over_privileged_tool_request_is_rejected(admin_client, research_env):
    with pytest.raises(ValueError):
        validate_spec({**_valid_spec(), "shell": "unsafe"})

    decision = evaluate_auto_authorization({**_valid_spec(), "shell": "unsafe"}, owner="session_" + "a" * 32)
    assert not decision.auto_approve
    assert decision.label == "HUMAN_APPROVAL_REQUIRED"

    payload = {**_request(), "shell": "unsafe"}
    created = admin_client.post("/api/v1/chat/research-runs", json=payload, headers=_headers())
    assert created.status_code == 422


@pytest.mark.xfail(
    strict=True,
    reason="BLOCKED offline: no authorized real admissions dataset, no configured research model key "
    "(RESEARCH_LLM_API_KEY/MINIMAX_API_KEY), no pinned sha256 sandbox image; real Deep Agents Worker "
    "execution cannot be reproduced here",
)
def test_s09_worker_completes_real_deep_agents_execution():
    _blocked(
        "authorized real admissions dataset",
        "configured research model key (RESEARCH_LLM_API_KEY/MINIMAX_API_KEY)",
        "pinned sha256 sandbox image",
    )


@pytest.mark.xfail(
    strict=True,
    reason="BLOCKED offline: no pinned sha256 sandbox image, no authorized real admissions dataset and "
    "no independent host Oracle on real data; real Sandbox analysis plus Oracle verification cannot be "
    "reproduced here",
)
def test_s10_sandbox_real_analysis_and_oracle_verification():
    _blocked(
        "pinned sha256 sandbox image",
        "authorized real admissions dataset",
        "independent host Oracle verification on real data",
    )


def test_s11_insufficient_data_degrades_without_verified_recommendation():
    from server.agent.admissions_research_taskrun import ResearchConflict

    item = _degraded_report_item()
    report = render_aggregate_report(item)
    assert "状态: NEEDS_REVIEW" in report
    assert "覆盖缺口" in report
    assert "不是录取预测" in report
    assert "VERIFIED_RESEARCH" not in report

    item["result"]["admission_recommendation_verified"] = True
    with pytest.raises(ResearchConflict):
        render_aggregate_report(item)


def test_s12_ordinary_consultation_unaffected_when_research_disabled(monkeypatch):
    monkeypatch.setenv("ADMISSIONS_RESEARCH_ENABLED", "false")
    gate = research_gate()
    assert not gate.enabled
    assert any("主开关" in reason for reason in gate.reasons)

    message = "请解释平行志愿的投档规则"
    assert classify_request(message).path == POLICY_RAG
    assert not requires_managed_admissions_research(message)


def test_s13_repeated_submission_reuses_one_active_task(admin_client, research_env):
    first = admin_client.post("/api/v1/chat/research-runs", json=_request(), headers=_headers()).json()
    second = admin_client.post("/api/v1/chat/research-runs", json=_request(), headers=_headers()).json()
    assert first["run_id"] == second["run_id"]
    assert first["status"] == second["status"] == "APPROVED"


def test_s14_cross_session_private_report_access_is_rejected(admin_client, research_env):
    created = admin_client.post("/api/v1/chat/research-runs", json=_request(), headers=_headers()).json()
    other = "session-other-1234"
    denied = admin_client.get(
        f"/api/v1/chat/research-runs/{created['run_id']}/report",
        params={"session_id": other},
        headers=_headers(other),
    )
    assert denied.status_code == 404
    assert "private, no-store" in denied.headers["cache-control"]


@pytest.mark.xfail(
    strict=True,
    reason="BLOCKED offline: no production environment, no authorized real admissions dataset and no "
    "configured research model key; frontend-to-private-report end-to-end flow cannot be re-run here",
)
def test_s15_frontend_to_private_report_end_to_end_flow():
    _blocked(
        "production-like environment with frontend and private journal",
        "authorized real admissions dataset",
        "configured research model key",
    )


def test_supporting_offline_capability_endpoint_reports_missing_prerequisites(admin_client):
    session_id = "session-capability-1234"
    response = admin_client.get(
        "/api/v1/chat/research-runs/capability",
        params={"session_id": session_id},
        headers={"Authorization": f"Bearer {create_session_token(session_id)}"},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["enabled"] is False
    assert body["execution_ready"] is False
    assert any("研究模型凭据" in reason for reason in body["reasons"])
