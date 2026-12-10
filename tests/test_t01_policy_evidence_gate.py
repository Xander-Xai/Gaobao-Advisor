"""T-01: policy evidence gate and terminal refusal contract.

SQL fact rows are a separate evidence class from retrieved policy text. A
policy/knowledge question without RAG evidence must refuse even when unrelated
SQL rows are present, a terminal REFUSE must never reach the model, and the
done event must describe the answer that was actually delivered.
"""

from __future__ import annotations

import json

import pytest

import server.routes.chat as chat

_POLICY_MESSAGE = "平行志愿的投档规则是什么"
_FACT_MESSAGE = "2024年某大学最低分是多少分"


def _events(items: list[str]) -> list[dict]:
    return [json.loads(item[len("data: ") :]) for item in items if item.startswith("data: ")]


def _install_turn_stubs(monkeypatch, graph_result: dict, *, api_key: str = "sk-test"):
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.delenv("GAOBAO_RUNTIME_PROFILE", raising=False)
    monkeypatch.setenv("GAOBAO_DETERMINISTIC_FIRST", "1")

    class _Graph:
        def invoke(self, state):
            return {**state, **graph_result}

    monkeypatch.setattr(chat, "get_advisor_graph", lambda: _Graph())
    monkeypatch.setattr(chat, "_load_chat_state", lambda session_id, slots: ({}, {}))
    monkeypatch.setattr(chat, "load_llm_config", lambda: {"api_key": api_key})
    monkeypatch.setattr(chat, "chat_rewrite_enabled", lambda: False)
    monkeypatch.setattr(chat, "feedback_node", lambda state: {})
    monkeypatch.setattr(
        chat,
        "memory_node",
        lambda state: {**state, "trace": [*state.get("trace", []), {"node": "memory_update", "event": "persisted"}]},
    )
    monkeypatch.setattr(chat, "quality_judge_node", lambda state: {"quality_grade": "pass"})


def _candidate_spy(monkeypatch, answer: str = "模型回答"):
    calls: list[dict] = []

    async def _candidate(state):
        calls.append(state)
        return answer, False

    monkeypatch.setattr(chat, "generate_chat_candidate", _candidate)
    return calls


async def _run_turn(
    monkeypatch, message: str, graph_result: dict, *, api_key: str = "sk-test", answer: str = "模型回答"
) -> tuple[list[dict], str, dict, list[dict]]:
    _install_turn_stubs(monkeypatch, graph_result, api_key=api_key)
    calls = _candidate_spy(monkeypatch, answer)
    raw = [item async for item in chat._sse_generator("t01-session", "gaokao", message, None)]
    events = _events(raw)
    assert events and events[-1]["type"] == "done"
    delivered = "".join(event.get("content", "") for event in events if event.get("type") == "token")
    return events, delivered, events[-1], calls


def _policy_graph_result(**overrides) -> dict:
    result = {
        "reply": "通用模板答复",
        "template_reply": "通用模板答复",
        "reply_source": "template",
        "knowledge_query": True,
        "rag_evidence": False,
    }
    result.update(overrides)
    return result


def _assert_refusal(delivered: str, done: dict, calls: list) -> None:
    assert chat._POLICY_EVIDENCE_REFUSAL in delivered
    assert "通用模板答复" not in delivered
    assert calls == []
    assert done["route"] == "REFUSE"
    assert done["path"] == "EXPECTED_REFUSAL"
    assert done["engine"] == "deterministic_template"
    assert done["degraded"] is True


@pytest.mark.asyncio
async def test_policy_without_rag_refuses_despite_unrelated_sql(monkeypatch):
    _, delivered, done, calls = await _run_turn(
        monkeypatch,
        _POLICY_MESSAGE,
        _policy_graph_result(
            data_query_results={"match_schools": [{"school_name": "示例大学（合成）", "min_score": 600}]}
        ),
    )
    _assert_refusal(delivered, done, calls)


@pytest.mark.asyncio
async def test_explicit_refuse_route_is_terminal_despite_unrelated_sql(monkeypatch):
    _, delivered, done, calls = await _run_turn(
        monkeypatch,
        _FACT_MESSAGE,
        {
            "reply": "通用模板答复",
            "template_reply": "通用模板答复",
            "reply_source": "template",
            "route_path": "REFUSE",
            "knowledge_query": False,
            "rag_evidence": False,
            "data_query_results": {"match_schools": [{"school_name": "示例大学（合成）", "min_score": 600}]},
        },
    )
    _assert_refusal(delivered, done, calls)


@pytest.mark.asyncio
async def test_policy_without_any_evidence_refuses(monkeypatch):
    _, delivered, done, calls = await _run_turn(monkeypatch, _POLICY_MESSAGE, _policy_graph_result())
    _assert_refusal(delivered, done, calls)


@pytest.mark.asyncio
async def test_policy_with_matching_rag_evidence_allows_model_answer(monkeypatch):
    evidence = "平行志愿投档时，考生应按顺序填报院校志愿，投档遵循分数优先原则。"
    graph_result = _policy_graph_result(
        rag_evidence=True,
        rag_state="RAG_ENABLED",
        rag_sources=[{"source": "G1_policy § 平行志愿"}],
        rag_chunks=[{"source": "G1_policy § 平行志愿", "text": evidence}],
    )
    events, delivered, done, calls = await _run_turn(
        monkeypatch, _POLICY_MESSAGE, graph_result, api_key="sk-test", answer=evidence
    )
    assert len(calls) == 1
    assert evidence in delivered
    assert chat._POLICY_EVIDENCE_REFUSAL not in delivered
    assert done["route"] == "POLICY_RAG"
    assert done["path"] == "LLM_FIRST_PASS"
    assert done["engine"] == "llm_draft"
    assert done["degraded"] is False
    assert not any(event.get("type") == "degraded" for event in events)


@pytest.mark.asyncio
async def test_sql_fact_with_rows_and_slots_stays_deterministic(monkeypatch):
    answer = "示例大学（合成）2024 年最低分为 600 分。"
    graph_result = {
        "reply": answer,
        "template_reply": answer,
        "reply_source": "template",
        "knowledge_query": False,
        "rag_evidence": False,
        "slots": {"province": "示例省·甲", "score": 590, "subject": "物理类"},
        "data_query_results": {
            "match_schools": [{"school_name": "示例大学（合成）", "min_score": 600, "year": 2024}]
        },
    }
    _, delivered, done, calls = await _run_turn(monkeypatch, _FACT_MESSAGE, graph_result)
    assert calls == []
    assert "600" in delivered
    assert chat._POLICY_EVIDENCE_REFUSAL not in delivered
    assert done["route"] == "SQL_FACT"
    assert done["path"] == "DETERMINISTIC_PATH"
    assert done["engine"] == "deterministic_template"


@pytest.mark.asyncio
async def test_refuse_without_llm_key_still_delivers_bounded_refusal(monkeypatch):
    _, delivered, done, calls = await _run_turn(
        monkeypatch,
        _POLICY_MESSAGE,
        _policy_graph_result(),
        api_key="",
    )
    _assert_refusal(delivered, done, calls)


def test_finalize_forces_refusal_for_policy_without_rag(monkeypatch):
    _install_turn_stubs(monkeypatch, {})
    state = {
        "knowledge_query": True,
        "rag_evidence": False,
        "route_path": "POLICY_RAG",
        "reply": "通用模板答复",
        "template_reply": "通用模板答复",
        "data_query_results": {"match_schools": [{"school_name": "示例大学（合成）", "min_score": 600}]},
        "trace": [],
    }
    final, _ = chat._finalize_chat_answer(state, "模型草稿", model_generated=True)
    assert chat._POLICY_EVIDENCE_REFUSAL in final["reply"]
    assert "通用模板答复" not in final["reply"]
