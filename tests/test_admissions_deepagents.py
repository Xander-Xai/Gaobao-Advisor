"""Business research uses actual SQL and compiled subgraphs, no provider calls."""

import json
import logging

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from db.models import AdmissionScore, EnrollmentPlan, School
from server.agent import admissions_deepagents as research

SCOPE = research.ResearchScope((1, 2), 3, "广东", "物理", "本科批", 2024, 2024)


def test_model_id_accepts_scoped_provider_ids_with_slashes():
    assert research.MODEL_RE.fullmatch("openai:Qwen/Qwen3-8B")
    assert not research.MODEL_RE.fullmatch("openai:Qwen/../secret")
    assert not research.MODEL_RE.fullmatch("openai:Qwen/..")
    assert not research.MODEL_RE.fullmatch("openai:Qwen/Qwen3-8B;drop")


@pytest.fixture
def sessions():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    School.__table__.create(engine)
    AdmissionScore.__table__.create(engine)
    EnrollmentPlan.__table__.create(engine)
    with Session(engine) as session:
        for school in (1, 2, 9):
            session.add(School(id=school, name=f"Research School {school}", province="广东"))
            session.add(
                AdmissionScore(
                    school_id=school,
                    major_id=3,
                    province="广东",
                    subject_type="物理",
                    batch="本科批",
                    year=2024,
                    min_score=600,
                    min_rank=12345,
                )
            )
            session.add(
                EnrollmentPlan(
                    school_id=school,
                    major_id=3,
                    province="广东",
                    batch="本科批",
                    year=2024,
                    plan_count=10,
                    subject_requirement="物理必选",
                )
            )
        session.commit()
    yield lambda: Session(engine)
    engine.dispose()


def controller(*, submit=True, mutate=None, delegate_count=2, repeat=False):
    def factory(model_id, tools, subagents):
        assert model_id == "openai:test-model"
        assert len(tools) == 1 and tools[0].__name__ == "submit_research"
        assert {a["name"] for a in subagents} == {"admission-history", "enrollment-plans"}

        class Agent:
            def invoke(self, state, **kwargs):
                assert "广东" not in json.dumps(state, ensure_ascii=False)
                received = {}
                for a in subagents[:delegate_count]:
                    outcome = a["runnable"].invoke({"messages": [{"role": "user", "content": "research"}]})
                    value = json.loads(outcome["messages"][-1].content)
                    assert set(value) == {
                        "kind",
                        "receipt",
                        "row_count",
                        "missing_count",
                        "ambiguous_count",
                        "incomplete_count",
                    }
                    assert "12345" not in json.dumps(value)
                    received[a["name"]] = value["receipt"]
                if repeat:
                    outcome = subagents[0]["runnable"].invoke({"messages": [{"role": "user", "content": "research"}]})
                    assert json.loads(outcome["messages"][-1].content)["reused"] is True
                if submit:
                    tools[0](received["admission-history"], received["enrollment-plans"])
                if mutate:
                    mutate()
                return {"messages": []}

        return Agent()

    return factory


def run(sessions, factory):
    return research.run_admissions_research(
        SCOPE,
        sessions,
        "openai:test-model",
        approval_ref="local-approval",
        authorized=True,
        model_authorized=True,
        agent_factory=factory,
    )


def test_two_real_sql_subgraphs_and_verified_host_report(sessions):
    receipt = run(sessions, controller())
    assert receipt["status"] == "VERIFIED_RESEARCH"
    assert receipt["engine"] == "injected_test_controller"
    assert receipt["admission_recommendation_verified"] is False
    for records in receipt["evidence"].values():
        assert {r["school_id"] for r in records} == {1, 2}


def test_host_finalizes_complete_receipts_when_model_omits_submit(sessions):
    receipt = run(sessions, controller(submit=False))
    assert receipt["status"] == "VERIFIED_RESEARCH"
    assert receipt["host_finalized_submission"] is True
    assert receipt["evidence"]


def test_missing_delegation_receipt_cannot_publish(sessions):
    receipt = run(sessions, controller(submit=False, delegate_count=1))
    assert receipt["status"] == "BLOCKED"
    assert receipt["error"] == "unverified_finish"
    assert "evidence" not in receipt


def test_repeated_delegation_is_idempotent_not_fatal(sessions):
    receipt = run(sessions, controller(repeat=True))
    assert receipt["status"] == "VERIFIED_RESEARCH"
    assert receipt["repeated_delegations"] == 1
    assert receipt["receipt_ids"] == receipt["receipt_ids"]


def test_source_change_after_delegation_blocks(sessions):
    def mutate():
        with sessions() as session:
            row = session.query(AdmissionScore).filter_by(school_id=1).one()
            row.min_score = 610
            session.commit()

    receipt = run(sessions, controller(mutate=mutate))
    assert receipt["error"] == "source_changed"
    assert "evidence" not in receipt


def test_missing_plan_is_explicit_partial(sessions):
    with sessions() as session:
        session.query(EnrollmentPlan).filter_by(school_id=2).delete()
        session.commit()
    receipt = run(sessions, controller())
    assert receipt["status"] == "VERIFIED_PARTIAL_RESEARCH"
    assert receipt["coverage"]["enrollment-plans"]["missing"] == [[2, 2024]]


def test_empty_history_blocks_before_model_or_sandbox(sessions):
    with sessions() as session:
        session.query(AdmissionScore).filter(AdmissionScore.school_id.in_(SCOPE.school_ids)).delete(
            synchronize_session=False
        )
        session.commit()

    def forbidden(*args, **kwargs):
        pytest.fail("Empty history must not construct a paid model")

    result = research.run_admissions_research(
        SCOPE,
        sessions,
        "openai:test-model",
        approval_ref="local-approval",
        authorized=True,
        model_authorized=True,
        agent_factory=forbidden,
        analysis_image_id="sha256:" + "a" * 64,
    )
    assert result["status"] == "BLOCKED"
    assert result["engine"] == "deterministic_preflight"
    assert result["error"] == research.NO_HISTORY_REASON
    assert result["observed_model_messages"] == 0
    assert result["provider_usage"] is None
    assert "evidence" not in result


def test_requires_model_consent(sessions):
    with pytest.raises(ValueError, match="authorization"):
        research.run_admissions_research(
            SCOPE,
            sessions,
            "openai:test-model",
            approval_ref="local-approval",
            authorized=True,
        )


def test_actual_sdk_builds_specialized_delegation_graph(monkeypatch):
    pytest.importorskip("deepagents")
    pytest.importorskip("langchain_openai")
    monkeypatch.setenv("OPENAI_API_KEY", "sdk-construction-test-only")
    monkeypatch.setenv("RESEARCH_LLM_PROVIDER", "openai")
    monkeypatch.setenv("RESEARCH_LLM_MODEL", "research-sdk-no-call")
    monkeypatch.setenv("RESEARCH_LLM_API_KEY", "synthetic-sdk-test")
    monkeypatch.setenv("RESEARCH_LLM_BASE_URL", "https://example.invalid/v1")

    def submit_research(history_receipt: str, plans_receipt: str) -> str:
        """Submit research receipts."""
        return "ok"

    specs = [
        {
            "name": name,
            "description": f"Research {name}",
            "runnable": research.build_research_subgraph(name, lambda kind: kind),
        }
        for name in ("admission-history", "enrollment-plans")
    ]
    graph = research.build_deep_agent("openai:research-sdk-no-call", [submit_research], specs)
    assert callable(graph.invoke)
    assert "tools" in graph.get_graph().nodes


def test_actual_sdk_task_and_todos_with_scripted_model(sessions, monkeypatch):
    """Real Deep Agents tool dispatch; only the provider transport is stubbed."""
    import re

    pytest.importorskip("deepagents")
    pytest.importorskip("langchain_openai")
    from langchain_core.messages import AIMessage
    from langchain_core.outputs import ChatGeneration, ChatResult
    from langchain_openai import ChatOpenAI

    monkeypatch.setenv("OPENAI_API_KEY", "sdk-dispatch-test-only")
    monkeypatch.setenv("RESEARCH_LLM_PROVIDER", "openai")
    monkeypatch.setenv("RESEARCH_LLM_MODEL", "research-sdk-dispatch-no-call")
    monkeypatch.setenv("RESEARCH_LLM_API_KEY", "synthetic-sdk-test")
    monkeypatch.setenv("RESEARCH_LLM_BASE_URL", "https://example.invalid/v1")
    requested = []

    def generate(self, messages, stop=None, run_manager=None, **kwargs):
        index = len(requested)
        requested.append(index)
        if index == 0:
            name = "write_todos"
            args = {"todos": [{"content": "Research history and plans", "status": "in_progress"}]}
        elif index in (1, 2):
            name = "task"
            args = {
                "subagent_type": ("admission-history", "enrollment-plans")[index - 1],
                "description": "Read the approved SQL scope and return the receipt.",
            }
        elif index == 3:
            name = "submit_research"
            ids = []
            for message in messages:
                if getattr(message, "type", "") == "tool" and getattr(message, "name", "") == "task":
                    matches = re.findall(r'"receipt"\s*:\s*"([0-9a-f]{64})"', str(message.content))
                    ids.extend(matches)
            assert len(ids) == 2
            args = {"history_receipt": ids[0], "plans_receipt": ids[1]}
        else:
            return ChatResult(generations=[ChatGeneration(message=AIMessage(content="Research finished"))])
        message = AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": f"call_{index}"}])
        return ChatResult(generations=[ChatGeneration(message=message)])

    monkeypatch.setattr(ChatOpenAI, "_generate", generate)
    receipt = research.run_admissions_research(
        SCOPE,
        sessions,
        "openai:research-sdk-dispatch-no-call",
        approval_ref="local-approval",
        authorized=True,
        model_authorized=True,
    )
    assert receipt["status"] == "VERIFIED_RESEARCH", repr(receipt) + f" requests={requested}"
    assert receipt["delegated_dimensions"] == ["admission-history", "enrollment-plans"]
    assert len(requested) == 5
    assert receipt["provider_billing_verified"] is False


@pytest.mark.parametrize("first_error", [None, "oracle_mismatch", "sandbox_cleanup_unverified"])
def test_deepagents_business_task_requires_verified_sandbox(sessions, monkeypatch, first_error):
    from server.agent import admissions_analysis_sandbox

    calls = []

    def sandbox(rows, scope, group_by, program, **kwargs):
        assert {row["school_id"] for row in rows} == {1, 2}
        assert group_by == ("school_id", "year")
        assert kwargs["authorized"] is True
        calls.append(program)
        if first_error and len(calls) == 1:
            return {
                "status": "BLOCKED",
                "error": first_error,
                "cleanup_verified": first_error != "sandbox_cleanup_unverified",
            }
        result = admissions_analysis_sandbox._expected(rows, group_by)
        encode = admissions_analysis_sandbox._json
        digest = admissions_analysis_sandbox._digest
        return {
            "status": "VERIFIED_DESCRIPTIVE_ANALYSIS",
            "cleanup_verified": True,
            "result": result,
            "result_sha256": digest(encode(result)),
            "input_sha256": digest(encode({"rows": rows, "group_by": group_by})),
        }

    monkeypatch.setattr(admissions_analysis_sandbox, "execute_admissions_analysis", sandbox)

    def factory(model_id, tools, subagents):
        class Agent:
            def invoke(self, state, **kwargs):
                refs = {}
                for spec in subagents:
                    result = spec["runnable"].invoke({"messages": [{"role": "user", "content": "research"}]})
                    refs[spec["name"]] = json.loads(result["messages"][-1].content)["receipt"]
                first = json.loads(tools[1]("print('bounded analysis')"))
                if first["retry_allowed"]:
                    assert first["error"] == "oracle_mismatch"
                    second = json.loads(tools[1]("print('corrected analysis')"))
                    assert second["status"] == "VERIFIED_DESCRIPTIVE_ANALYSIS"
                    assert second["retry_allowed"] is False
                elif first_error:
                    with pytest.raises(ValueError, match="not authorized"):
                        tools[1]("print('unsafe retry')")
                    return {"messages": []}
                with pytest.raises(ValueError, match="not authorized"):
                    tools[1]("print('unnecessary retry')")
                tools[0](refs["admission-history"], refs["enrollment-plans"])
                return {"messages": []}

        return Agent()

    receipt = research.run_admissions_research(
        SCOPE,
        sessions,
        "openai:test-model",
        approval_ref="local-approval",
        authorized=True,
        model_authorized=True,
        agent_factory=factory,
        analysis_image_id="sha256:" + "a" * 64,
    )
    if first_error == "sandbox_cleanup_unverified":
        assert receipt["status"] == "BLOCKED"
        assert len(calls) == 1
        assert "evidence" not in receipt
        return
    assert len(calls) == (2 if first_error else 1)
    assert len(receipt["sandbox_attempts"]) == len(calls)
    assert receipt["status"] == "VERIFIED_RESEARCH"
    assert receipt["sandbox_analysis"]["status"] == "VERIFIED_DESCRIPTIVE_ANALYSIS"
    assert "独立核验的沙箱描述性统计" in research.render_verified_research(receipt)
    receipt["sandbox_analysis"]["input_sha256"] = "b" * 64
    with pytest.raises(ValueError, match="Sandbox evidence mismatch"):
        research.render_verified_research(receipt)


def test_exception_message_is_not_logged(sessions, caplog):
    sentinel = "PRIVATE_ROW_SECRET_EXCEPTION"

    def factory(model_id, tools, subagents):
        class Agent:
            def invoke(self, state, **kwargs):
                raise RuntimeError(sentinel)

        return Agent()

    caplog.set_level(logging.WARNING)
    receipt = research.run_admissions_research(
        SCOPE,
        sessions,
        "openai:test-model",
        approval_ref="local-approval",
        authorized=True,
        model_authorized=True,
        agent_factory=factory,
    )
    assert receipt["status"] == "BLOCKED"
    assert receipt["error"] == "research_failed"
    assert receipt["error_type"] == "RuntimeError"
    assert "RuntimeError" in caplog.text
    assert sentinel not in caplog.text
    assert "evidence" not in receipt


def test_private_report_requires_verified_evidence(sessions):
    receipt = run(sessions, controller())
    rendered = research.render_verified_research(receipt)
    assert receipt["evidence_sha256"] in rendered
    assert "12345" in rendered
    assert "选科要求原文保留" in rendered
    assert "录取概率" in rendered
    receipt["evidence"]["admission-history"][0]["min_score"] = 999
    with pytest.raises(ValueError, match="digest"):
        research.render_verified_research(receipt)


def test_private_report_preserves_partial_and_blocks_unsubmitted(sessions):
    with sessions() as session:
        session.query(EnrollmentPlan).filter_by(school_id=2).delete()
        session.commit()
    receipt = run(sessions, controller())
    rendered = research.render_verified_research(receipt)
    assert "VERIFIED_PARTIAL_RESEARCH" in rendered
    assert '"missing":[[2,2024]]' in rendered
    with pytest.raises(ValueError, match="verified"):
        research.render_verified_research(run(sessions, controller(submit=False, delegate_count=1)))


def test_managed_research_rejects_direct_cli_before_io(monkeypatch, tmp_path):
    from server.agent.admissions_deepagents import main

    monkeypatch.setenv("ADMISSIONS_RESEARCH_ENABLED", "true")
    output = tmp_path / "unapproved.json"
    with pytest.raises(SystemExit) as exc:
        main(
            [
                "--authorized-data",
                "--authorize-model-call",
                "--approval-ref",
                "offline",
                "--school-ids",
                "101",
                "102",
                "--major-id",
                "42",
                "--province",
                "广东",
                "--subject-type",
                "物理",
                "--batch",
                "本科",
                "--year-from",
                "2022",
                "--year-to",
                "2024",
                "--model",
                "openai:approved-model",
                "--out",
                str(output),
            ]
        )
    assert exc.value.code == 2
    assert not output.exists()


def test_synthetic_school_rows_are_rejected_before_model_construction(sessions):
    with sessions() as session:
        session.query(School).filter(School.id.in_((1, 2))).update(
            {School.special_type: "SYNTHETIC_DEMO_DATA"}, synchronize_session=False
        )
        session.commit()

    with sessions() as session:
        assert research.read_research_rows(session, SCOPE, "admission-history") == []
        assert research.read_research_rows(session, SCOPE, "enrollment-plans") == []

    def no_model(*args, **kwargs):
        pytest.fail("synthetic fixture rows must be rejected before Agent construction")

    result = research.run_admissions_research(
        SCOPE,
        sessions,
        "openai:test-model",
        approval_ref="explicit-test-authorization",
        authorized=True,
        model_authorized=True,
        agent_factory=no_model,
        analysis_image_id="sha256:" + "a" * 64,
    )
    assert result["engine"] == "deterministic_preflight"
    assert result["error"] == research.NO_HISTORY_REASON
    assert result["observed_model_messages"] == 0
