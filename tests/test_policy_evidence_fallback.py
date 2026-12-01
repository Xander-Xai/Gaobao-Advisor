"""Controlled-degradation contract for policy answers.

When a model draft is empty or is rejected by a deterministic gate, the answer
must still carry the retrieved policy content and citation instead of a
content-less status template. The fallback is extractive: it only quotes corpus
text, so it cannot invent a school, score or policy rule.
"""

from __future__ import annotations

import re

import pytest

import server.routes.chat as chat
from server.graph.nodes.render import (
    _DISCLAIMER,
    build_knowledge_evidence_reply,
    render_reply_node,
)


def _normalise(text: str) -> str:
    return re.sub(r"[\s*#>`（）：:；;，,。.]+", "", text)


def _state(text: str, source: str) -> dict:
    return {
        "knowledge_query": True,
        "rag_evidence": True,
        "rag_chunks": [
            {
                "group_id": source.split(" § ")[0],
                "section_title": source.split(" § ")[-1],
                "source": source,
                "text": text,
            }
        ],
    }


@pytest.mark.parametrize(
    ("text", "source", "snippet"),
    [
        (
            "## 专业选择方法\n\n合成示例把专业选择拆成四个问题：\n\n"
            "1. 这个专业要学什么核心课程、对数学 / 物理 / 化学的要求有多高；\n"
            "2. 毕业去向以就业、考研还是考编为主；",
            "G2_major_school § 专业选择方法",
            "这个专业要学什么核心课程、对数学 / 物理 / 化学的要求有多高",
        ),
        (
            "## 数据可信度分级\n\n* **T3**：可交叉验证的第三方整理；\n* **T4**：单一来源或无法验证的信息。",
            "G5_data_format § 数据可信度分级",
            "单一来源或无法验证的信息",
        ),
        (
            "## 术语速查表\n\n* **位次**：考生成绩在全省同类考生中的排序位置；\n"
            "* **一分一段**：把分数与累计人数对应起来的统计表；",
            "G6_quick_ref § 术语速查表",
            "位次：考生成绩在全省同类考生中的排序位置",
        ),
    ],
)
def test_extractive_fallback_preserves_policy_content(text: str, source: str, snippet: str) -> None:
    reply = build_knowledge_evidence_reply(_state(text, source))
    assert reply
    assert _normalise(snippet) in _normalise(reply)
    assert source in reply


def test_render_uses_evidence_template_for_knowledge_query() -> None:
    result = render_reply_node(
        _state(
            "## 术语速查表\n\n* **位次**：考生成绩在全省同类考生中的排序位置；",
            "G6_quick_ref § 术语速查表",
        )
    )
    assert result["reply_source"] == "template"
    assert result["template_reply"] == result["reply"]
    assert "术语速查表" in result["reply"]


def test_evidence_fallback_drops_synthetic_school_examples() -> None:
    text = (
        "## 院校层次说明（合成示例）\n\n"
        '* **北辰示例科技大学（合成）** 记为"985（示例）"层次；\n'
        '* **海岳示例师范大学（合成）** 记为"211（示例）"层次。'
    )
    result = render_reply_node(_state(text, "G2_major_school § 院校层次说明"))
    # No usable non-synthetic sentence remains, so the generic renderer runs
    # and the fictional institutions are not presented as recommendations.
    assert "北辰示例科技大学" not in result.get("reply", "")
    assert "海岳示例师范大学" not in result.get("reply", "")


def test_rejected_draft_degrades_to_grounded_evidence(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: list[str] = []
    monkeypatch.setattr(
        chat,
        "quality_judge_node",
        lambda state: {
            "quality_grade": "fail",
            "quality_scored": True,
            "quality_scores": {"factual": 5},
            "aggregate_score": 5.0,
            "hallucination_flags": ["entity_major_unverified:物理学"],
        },
    )
    monkeypatch.setattr(
        chat,
        "memory_node",
        lambda state: (
            captured.append(state["reply"])
            or {"trace": [*state.get("trace", []), {"node": "memory_update", "event": "persisted"}]}
        ),
    )

    source = _state(
        "## 专业选择方法\n\n1. 这个专业要学什么核心课程、对数学 / 物理 / 化学的要求有多高；",
        "G2_major_school § 专业选择方法",
    )
    evidence = build_knowledge_evidence_reply(source)
    state = {
        "knowledge_query": True,
        "rag_evidence": True,
        "rag_chunks": source["rag_chunks"],
        "input_text": "选专业时应该关注哪些课程要求？",
        "reply": evidence,
        "template_reply": evidence,
        "trace": [],
    }
    final, degraded = chat._finalize_chat_answer(
        state, "这个专业要学什么核心课程，物理学专业不错。", model_generated=True
    )

    assert degraded is True
    assert final["review_reason_codes"] == ["JUDGE_REJECTED"]
    assert "这个专业要学什么核心课程" in final["reply"]
    assert final["reply"].endswith(_DISCLAIMER) or _DISCLAIMER.strip() in final["reply"]
    assert captured and "这个专业要学什么核心课程" in captured[0]


def _persist_only(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        chat,
        "memory_node",
        lambda state: {"trace": [*state.get("trace", []), {"node": "memory_update", "event": "persisted"}]},
    )


def test_synthetic_school_claim_in_knowledge_draft_falls_back(monkeypatch: pytest.MonkeyPatch) -> None:
    _persist_only(monkeypatch)
    evidence = build_knowledge_evidence_reply(
        _state("## 规划方法\n\n先明确目标，再拆分学期计划。", "G4_life_planning § 规划方法")
    )
    state = {
        "knowledge_query": True,
        "rag_evidence": True,
        "input_text": "大学生活规划应该怎么开始？",
        "reply": evidence,
        "template_reply": evidence,
        "trace": [],
    }
    final, degraded = chat._finalize_chat_answer(state, "北辰示例科技大学（合成）属于985层次。", model_generated=True)
    assert degraded is True
    assert "SYNTHETIC_SCHOOL_CLAIM" in final["review_reason_codes"]
    assert "北辰示例科技大学" not in final["reply"]
    assert "先明确目标" in final["reply"]


def test_synthetic_school_rows_are_not_rejected_for_sql_answers(monkeypatch: pytest.MonkeyPatch) -> None:
    _persist_only(monkeypatch)
    monkeypatch.setattr(chat, "quality_judge_node", lambda state: {"quality_grade": "pass"})
    state = {
        "knowledge_query": False,
        "rag_evidence": False,
        "input_text": "示例省 600 分能报哪些学校？",
        "reply": "模板",
        "template_reply": "模板",
        "trace": [],
    }
    final, degraded = chat._finalize_chat_answer(state, "推荐星河大学（合成）。", model_generated=True)
    assert degraded is False
    assert "星河大学（合成）" in final["reply"]


def test_generic_knowledge_draft_without_evidence_overlap_falls_back(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _persist_only(monkeypatch)
    evidence = build_knowledge_evidence_reply(
        _state(
            "## 数据可信度分级\n\n合成示例使用四级标签描述数据可信度：\n"
            "* **T1**：官方发布；\n* **T4**：单一来源或无法验证的信息。",
            "G5_data_format § 数据可信度分级",
        )
    )
    state = {
        "knowledge_query": True,
        "rag_evidence": True,
        "rag_chunks": _state("", "")["rag_chunks"],
        "input_text": "数据可信度是怎么分级的？",
        "reply": evidence,
        "template_reply": evidence,
        "trace": [],
    }
    final, degraded = chat._finalize_chat_answer(
        state, "我理解您的要求，会严格遵守来源与数据规范。", model_generated=True
    )
    assert degraded is True
    assert "POLICY_EVIDENCE_UNGROUNDED" in final["review_reason_codes"]
    assert "四级标签" in final["reply"]


def test_grounded_knowledge_draft_is_kept(monkeypatch: pytest.MonkeyPatch) -> None:
    _persist_only(monkeypatch)
    monkeypatch.setattr(chat, "quality_judge_node", lambda state: {"quality_grade": "pass"})
    chunks = _state(
        "## 数据可信度分级\n\n合成示例使用四级标签描述数据可信度：\n"
        "* **T1**：官方发布；\n* **T4**：单一来源或无法验证的信息。",
        "G5_data_format § 数据可信度分级",
    )["rag_chunks"]
    state = {
        "knowledge_query": True,
        "rag_evidence": True,
        "rag_chunks": chunks,
        "input_text": "数据可信度是怎么分级的？",
        "reply": "模板",
        "template_reply": "模板",
        "trace": [],
    }
    draft = "合成示例使用四级标签描述数据可信度：T1 为官方发布，T4 为单一来源或无法验证的信息。"
    final, degraded = chat._finalize_chat_answer(state, draft, model_generated=True)
    assert degraded is False
    assert draft in final["reply"]
