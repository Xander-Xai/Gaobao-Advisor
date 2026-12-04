"""Contract and regression gates for the default-on managed research capability.

These are deterministic server-side checks. They are NOT a real-model, real-data
acceptance claim; see docs/validation/research-default-governance-20261204.md.
"""

import pytest

from server.agent.admissions_analysis_sandbox import _expected
from server.agent.admissions_research_taskrun import digest
from server.auth import create_session_token


@pytest.fixture
def research_env(tmp_path, monkeypatch):
    tmp_path.chmod(0o700)
    monkeypatch.delenv("ADMISSIONS_RESEARCH_EMERGENCY_STOP", raising=False)
    monkeypatch.delenv("APP_ENV", raising=False)
    monkeypatch.delenv("GAOBAO_RUNTIME_PROFILE", raising=False)
    monkeypatch.setenv("ADMISSIONS_RESEARCH_DATASET_REF", "approved-catalog-v1")
    monkeypatch.setenv("ADMISSIONS_RESEARCH_JOURNAL", str(tmp_path / "research.sqlite"))
    monkeypatch.setenv("ADMISSIONS_RESEARCH_MODEL_ID", "openai:approved-model")
    monkeypatch.setenv("ADMISSIONS_RESEARCH_IMAGE_ID", "sha256:" + "a" * 64)
    monkeypatch.setenv("ADMISSIONS_RESEARCH_APPROVAL_REF", "approval-policy-2026-001")
    return tmp_path


def _request(session_id="session-owner-1234", key="chat-research-001"):
    return {
        "session_id": session_id,
        "idempotency_key": key,
        "scope": {
            "school_ids": [101, 102],
            "major_id": 42,
            "province": "广东",
            "subject_type": "物理",
            "batch": "本科",
            "year_from": 2022,
            "year_to": 2024,
        },
    }


def _headers(session_id="session-owner-1234"):
    return {"Authorization": f"Bearer {create_session_token(session_id)}"}


def test_capability_is_enabled_by_default_with_complete_config(research_env):
    from server.agent.research_capability import research_gate

    gate = research_gate()
    assert gate.enabled, gate.reasons
    assert gate.message == "复杂研究能力可用"


def test_missing_config_reports_explicit_reason_instead_of_fabricating(research_env, monkeypatch):
    from server.agent.research_capability import research_gate

    monkeypatch.delenv("ADMISSIONS_RESEARCH_IMAGE_ID")
    gate = research_gate()
    assert not gate.enabled
    assert any("ADMISSIONS_RESEARCH_IMAGE_ID" in reason for reason in gate.reasons)


def test_emergency_stop_disables_master_capability(research_env, monkeypatch):
    from server.agent.admissions_research_taskrun import configured_dataset
    from server.agent.research_capability import research_gate

    monkeypatch.setenv("ADMISSIONS_RESEARCH_EMERGENCY_STOP", "true")
    assert not research_gate().enabled
    with pytest.raises(ValueError):
        configured_dataset()


@pytest.mark.parametrize(
    ("message", "kwargs", "expected"),
    [
        ("北京大学2024年最低分是多少", {}, "SQL_FACT"),
        ("请解释平行志愿的投档规则", {}, "POLICY_RAG"),
        ("统计近三年录取分数的中位数", {}, "DETERMINISTIC_STAT"),
        ("请比较两所院校并结合专业约束制定志愿方案", {}, "DYNAMIC_RESEARCH"),
        ("我想报考但还没填省份", {"profile_complete": False}, "CLARIFY"),
        ("请解释平行志愿规则", {"rag_evidence": False}, "REFUSE"),
        ("比较两个专业的选科要求", {}, "POLICY_RAG"),
    ],
)
def test_routing_policy_selects_one_authoritative_path(message, kwargs, expected):
    from server.agent.research_routing import classify_request

    assert classify_request(message, **kwargs).path == expected


def test_rag_failure_never_promotes_to_deep_agents():
    from server.agent.research_routing import DYNAMIC_RESEARCH, REFUSE, classify_request

    route = classify_request("请解释什么是强基计划", knowledge_query=True, rag_evidence=False)
    assert route.path == REFUSE
    assert route.path != DYNAMIC_RESEARCH


def test_low_risk_request_is_auto_authorized_with_audit(admin_client, research_env):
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


def test_high_risk_request_stays_in_human_approval(admin_client, research_env, monkeypatch):
    monkeypatch.setenv("ENABLE_OUTBOUND_FETCH", "true")
    created = admin_client.post("/api/v1/chat/research-runs", json=_request(), headers=_headers())
    item = created.json()
    assert item["status"] == "PENDING_APPROVAL"

    audit = admin_client.get(
        f"/api/v1/chat/research-runs/{item['run_id']}/authorization-audit",
        params={"session_id": "session-owner-1234"},
        headers=_headers(),
    )
    assert audit.json()[0]["decision"] == "HUMAN_APPROVAL_REQUIRED"
    assert "outbound_fetch_enabled" in audit.json()[0]["reasons"]


def test_operator_created_run_never_self_authorizes(admin_client, research_env):
    from tests.conftest import auth_header, login

    operator = auth_header(login(admin_client, "operator"))
    created = admin_client.post(
        "/api/v1/admin/admissions-research/runs",
        json={
            "scope": _request()["scope"],
            "model_id": "openai:approved-model",
            "image_id": "sha256:" + "a" * 64,
            "approval_ref": "approval-policy-2026-001",
            "idempotency_key": "operator-governance-001",
        },
        headers=operator,
    )
    assert created.status_code == 201, created.text
    assert created.json()["status"] == "PENDING_APPROVAL"
    assert created.json()["approved_by"] is None


def test_repeated_submission_reuses_one_task(admin_client, research_env):
    first = admin_client.post("/api/v1/chat/research-runs", json=_request(), headers=_headers()).json()
    second = admin_client.post("/api/v1/chat/research-runs", json=_request(), headers=_headers()).json()
    assert first["run_id"] == second["run_id"]


def test_cross_session_report_access_is_rejected(admin_client, research_env):
    created = admin_client.post("/api/v1/chat/research-runs", json=_request(), headers=_headers()).json()
    other = "session-other-1234"
    denied = admin_client.get(
        f"/api/v1/chat/research-runs/{created['run_id']}/report",
        params={"session_id": other},
        headers=_headers(other),
    )
    assert denied.status_code == 404


def test_private_report_names_authorized_data_source():
    from server.agent.admissions_research_taskrun import render_aggregate_report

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
    scope = {
        "school_ids": [101, 102],
        "major_id": 42,
        "province": "广东",
        "subject_type": "物理",
        "batch": "本科",
        "year_from": 2022,
        "year_to": 2024,
    }
    result = {
        "status": "VERIFIED_PARTIAL_RESEARCH",
        "coverage": {"admission-history": [], "enrollment-plans": []},
        "evidence_sha256": digest({"admission-history": rows, "enrollment-plans": []}),
        "analysis": analysis,
        "analysis_sha256": digest(analysis),
        "admission_recommendation_verified": False,
        "spec_sha256": "abc",
    }
    item = {
        "run_id": "research_" + "a" * 32,
        "status": "NEEDS_REVIEW",
        "spec": {"scope": scope, "dataset_ref": "approved-catalog-v1"},
        "spec_sha256": "abc",
        "result": result,
    }
    report = render_aggregate_report(item)
    assert "数据来源" in report
    assert "approved-catalog-v1" in report


def test_supervisor_only_executes_approved_runs_in_bounded_batch(monkeypatch):
    from server.agent import research_supervisor

    calls = []

    class FakeJournal:
        def approved_candidates(self, *args):
            return ["research_" + "a" * 32, "research_" + "b" * 32]

    monkeypatch.setattr(research_supervisor, "worker_enabled", lambda: True)
    monkeypatch.setattr(research_supervisor, "open_configured_journal", lambda: FakeJournal())
    monkeypatch.setattr(research_supervisor, "configured_dataset", lambda: "approved-catalog-v1")
    monkeypatch.setenv("ADMISSIONS_RESEARCH_MODEL_ID", "openai:approved-model")
    monkeypatch.setenv("ADMISSIONS_RESEARCH_IMAGE_ID", "sha256:" + "a" * 64)
    monkeypatch.setattr("db.database.get_session", lambda: None)
    monkeypatch.setenv("ADMISSIONS_RESEARCH_WORKER_BATCH", "1")
    monkeypatch.setattr(
        research_supervisor,
        "execute",
        lambda *args, **kwargs: calls.append(args[1]) or {"status": "SUCCEEDED"},
        raising=False,
    )

    def fake_execute(journal, run_id, dataset, session_factory):
        calls.append(run_id)
        return {"status": "SUCCEEDED"}

    executed = research_supervisor.poll_once(execute=fake_execute)
    assert executed == ["research_" + "a" * 32]
    assert calls == ["research_" + "a" * 32]


def test_supervisor_is_inert_without_execution_readiness(monkeypatch):
    from server.agent import research_supervisor

    monkeypatch.setattr(research_supervisor, "worker_enabled", lambda: False)
    assert research_supervisor.poll_once() == []


def test_emergency_stop_blocks_claim_and_lease_guard(admin_client, research_env, monkeypatch):
    from server.agent.admissions_research_taskrun import ResearchConflict, open_configured_journal

    item = admin_client.post("/api/v1/chat/research-runs", json=_request(), headers=_headers()).json()
    journal = open_configured_journal()
    monkeypatch.setenv("ADMISSIONS_RESEARCH_EMERGENCY_STOP", "true")
    with pytest.raises(ResearchConflict):
        journal.claim(item["run_id"], "approved-catalog-v1")


def test_auto_authorization_daily_limit_downgrades_to_human_approval(admin_client, research_env, monkeypatch):
    monkeypatch.setenv("ADMISSIONS_RESEARCH_AUTO_DAILY_LIMIT", "1")
    first = admin_client.post(
        "/api/v1/chat/research-runs", json=_request(key="daily-limit-001"), headers=_headers()
    ).json()
    second = admin_client.post(
        "/api/v1/chat/research-runs", json=_request(key="daily-limit-002"), headers=_headers()
    ).json()
    assert first["status"] == "APPROVED"
    assert second["status"] == "PENDING_APPROVAL"

    audit = admin_client.get(
        f"/api/v1/chat/research-runs/{second['run_id']}/authorization-audit",
        params={"session_id": "session-owner-1234"},
        headers=_headers(),
    )
    assert "auto_daily_limit_reached" in audit.json()[0]["reasons"]
    assert audit.json()[0]["decision"] == "AUTO_AUTHORIZATION_DENIED"
