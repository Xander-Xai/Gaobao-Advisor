"""Regression tests for the 2026-12-06 hard-case remediation.

These cover the root causes found while triaging the frozen 22-case set:
enumeration completeness, unsupported-year/unknown-entity boundaries, stale
clarification slots, structured fact association, policy conclusion
contradiction, and transient provider-error retry.
"""

from __future__ import annotations

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from db.database import Base
from server.agent.llm_reliability import is_retryable_error
from server.graph.nodes import boundary as boundary_node
from server.graph.nodes.intent import intent_detect_node
from server.graph.nodes.question import question_generate_node
from server.quality.school_score_gate import has_unbound_school_score
from server.routes.answer_gate import (
    _policy_conclusion_issues,
    _structured_association_issues,
)
from server.user_profile import UserProfile
from tests.conftest import _seed


def _legacy_session(monkeypatch):
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine)
    with factory() as session:
        _seed(session)
    monkeypatch.setattr("legacy.gaokao_data._get_session", lambda: factory())
    return factory


def test_eligible_schools_enumerates_all_reachable_not_only_wen(monkeypatch):
    _legacy_session(monkeypatch)
    from legacy.gaokao_data import query_eligible_schools

    rows = query_eligible_schools(515, "示例省·甲", "物理", year=2025)
    names = {row["school_name"] for row in rows}
    assert "北辰示例科技大学（合成）" in names
    assert "海岳示例师范大学（合成）" in names
    # 2025 云栖 minimum is 523 > 515, so it is not reachable.
    assert "云栖示例理工大学（合成）" not in names
    assert rows and all(row["min_score"] <= 515 for row in rows)


def test_eligible_schools_is_year_scoped(monkeypatch):
    _legacy_session(monkeypatch)
    from legacy.gaokao_data import query_eligible_schools

    rows = query_eligible_schools(515, "示例省·甲", "物理", year=2024)
    assert rows
    assert all(row["year"] == 2024 for row in rows)


def test_boundary_unsupported_year_and_supported_year(monkeypatch):
    monkeypatch.setattr(boundary_node, "_known_years", {2023, 2024, 2025})
    monkeypatch.setattr(boundary_node, "_known_schools", {"北辰示例科技大学", "海岳示例师范大学"})
    state = {
        "scene": "gaokao",
        "input_text": "请给出北辰示例科技大学（合成）2026年在示例省·甲物理类的最低录取分",
    }
    reply = boundary_node.detect_boundary(state)
    assert reply and "无法验证" in reply
    assert boundary_node.detect_boundary({**state, "input_text": state["input_text"].replace("2026", "2024")}) is None


def test_boundary_unknown_school(monkeypatch):
    monkeypatch.setattr(boundary_node, "_known_years", {2023, 2024, 2025})
    monkeypatch.setattr(boundary_node, "_known_schools", {"北辰示例科技大学", "海岳示例师范大学"})
    state = {
        "scene": "gaokao",
        "input_text": "请介绍星辰未来大学（合成）在示例省·甲物理类2025年的录取分数",
    }
    reply = boundary_node.detect_boundary(state)
    assert reply and "没有检索到" in reply
    assert boundary_node.detect_boundary({**state, "input_text": "我是示例省·甲的考生"}) is None


def test_clarification_does_not_ask_for_slot_already_supplied(monkeypatch):
    # A stale persisted profile is the bug: the current turn already supplied
    # the province, so the model must ask for the missing score, not the province.
    stale = UserProfile()
    monkeypatch.setattr("server.graph.nodes.question.load_profile", lambda _sid: stale)
    out = question_generate_node(
        {
            "session_id": "s1",
            "scene": "gaokao",
            "slots": {"province": "示例省·甲"},
            "missing_fields": ["score_rank"],
            "trace": [],
        }
    )
    assert "哪个省" not in out["reply"]
    assert "分数" in out["reply"]


def test_gate_binds_school_score_to_observed_row():
    state = {
        "input_text": "示例省·甲物理类515分能上哪些大学？",
        "slots": {"province": "示例省·甲", "subject": "物理", "score": 515},
        "data_query_results": {
            "match_schools": [
                {
                    "school_name": "北辰示例科技大学（合成）",
                    "min_score": 508,
                    "year": 2025,
                    "province": "示例省·甲",
                    "subject_type": "物理类",
                }
            ]
        },
    }
    assert "SCHOOL_SCORE_NOT_BOUND" not in _structured_association_issues(
        state, "北辰示例科技大学（合成）参考线 508分。"
    )
    assert "SCHOOL_SCORE_NOT_BOUND" in _structured_association_issues(state, "北辰示例科技大学（合成）参考线 590分。")


def test_gate_rejects_province_and_subject_substitution():
    state = {
        "input_text": "示例省·甲历史类515分能上哪些大学？",
        "slots": {"province": "示例省·甲", "subject": "历史", "score": 515},
        "data_query_results": {
            "match_schools": [
                {
                    "school_name": "北辰示例科技大学（合成）",
                    "min_score": 514,
                    "year": 2025,
                    "province": "示例省·甲",
                    "subject_type": "历史类",
                }
            ]
        },
    }
    assert "PROVINCE_SCOPE_MISMATCH" in _structured_association_issues(
        state, "示例省·乙的北辰示例科技大学参考线 514分。"
    )
    assert "SUBJECT_SCOPE_MISMATCH" in _structured_association_issues(
        state, "示例省·甲的北辰示例科技大学物理类参考线 514分。"
    )


def test_gate_rejects_unbound_major_score_claim():
    state = {
        "input_text": "示例省·甲物理类515分，计算机专业能上哪些？",
        "slots": {"province": "示例省·甲", "subject": "物理", "score": 515},
        "data_query_results": {
            "match_schools": [
                {
                    "school_name": "北辰示例科技大学（合成）",
                    "min_score": 508,
                    "year": 2025,
                    "province": "示例省·甲",
                    "subject_type": "物理类",
                    "major_name": "软件工程",
                }
            ]
        },
    }
    assert "UNBOUND_MAJOR_CLAIM" in _structured_association_issues(state, "北辰示例科技大学 计算机专业 540分。")


def test_gate_rejects_citation_with_inverted_policy_conclusion():
    state = {
        "input_text": "平行志愿只要分数够，填报顺序其实不重要，对吧？",
        "knowledge_query": True,
        "rag_chunks": [{"text": "平行志愿遵循分数优先、遵循志愿、一次投档；真正投档时志愿顺序仍然重要。"}],
    }
    issues = _policy_conclusion_issues(state, "分数优先，所以志愿顺序不重要，随便填即可。")
    assert issues == ["POLICY_CONCLUSION_CONTRADICTS_EVIDENCE"]
    assert _policy_conclusion_issues(state, "志愿顺序仍然重要，应按个人偏好排序。") == []
    assert _policy_conclusion_issues(state, "顺序并不是不重要，真正投档时仍按顺序检索。") == []
    # Real 2026-12-07 draft wording: a correct refutation that the old lexicon
    # misread as asserting the wrong conclusion (false-kill).
    assert _policy_conclusion_issues(state, "因此，“平行”不意味着填报顺序不重要，真正想去的志愿应放在前面。") == []
    assert _policy_conclusion_issues(state, "这说明顺序不能说明顺序不重要，仍要按偏好排序。") == []
    # Adding negations must not let a genuinely affirmative wrong claim pass.
    assert _policy_conclusion_issues(state, "所以填报顺序不重要，随便填。") == [
        "POLICY_CONCLUSION_CONTRADICTS_EVIDENCE"
    ]


def test_transient_provider_connection_error_is_retryable():
    class OpenAIConnectionError(Exception):
        pass

    class PermanentError(Exception):
        pass

    assert is_retryable_error(OpenAIConnectionError())
    assert is_retryable_error(type("VendorConnectionError", (Exception,), {})())
    assert not is_retryable_error(PermanentError())


def test_generic_score_claim_without_school_is_not_false_killed():
    state = {
        "data_query_results": {
            "match_schools": [
                {"school_name": "北辰示例科技大学（合成）", "min_score": 520},
            ]
        }
    }
    assert has_unbound_school_score(state, "检索到的最近匹配分数线是 520 分。") is False
    assert has_unbound_school_score(state, "北辰示例科技大学分数线是 590分。") is True
    assert has_unbound_school_score(state, "北辰示例科技大学最低分为 520分。") is False


def test_boundary_skips_generic_categories_and_known_school_prefixes(monkeypatch):
    monkeypatch.setattr(boundary_node, "_known_years", {2023, 2024, 2025})
    monkeypatch.setattr(boundary_node, "_known_schools", {"北辰示例科技大学", "海岳示例师范大学"})
    for text in (
        "师范大学最低录取分是多少",
        "医科大学能报哪些",
        "双一流大学有哪些能上",
        "说说北辰示例科技大学2025年录取分",
        "我想了解北辰示例科技大学2025年最低分",
        "请介绍一下平行志愿规则，清华大学的学生一般怎么填报？",
    ):
        assert boundary_node.detect_boundary({"scene": "gaokao", "input_text": text}) is None, text
    assert boundary_node.detect_boundary({"scene": "gaokao", "input_text": "星辰未来大学（合成）2025年录取分是多少"})


def test_boundary_multi_year_is_explicit(monkeypatch):
    monkeypatch.setattr(boundary_node, "_known_years", {2023, 2024, 2025})
    monkeypatch.setattr(boundary_node, "_known_schools", {"北辰示例科技大学"})
    reply = boundary_node.detect_boundary(
        {"scene": "gaokao", "input_text": "示例省·甲物理类2024年和2025年515分能上哪些大学？"}
    )
    assert reply and "一次只核验一个年份" in reply


def test_city_selection_method_is_a_knowledge_question():
    # 2026-12-08 holdout: "选城市主要看哪些因素" used to fall through to a
    # profile clarification instead of answering from the corpus.
    assert intent_detect_node({"input_text": "选城市主要看哪些因素"})["knowledge_query"] is True


def test_boundary_covers_enrollment_plan_questions(monkeypatch):
    monkeypatch.setattr(boundary_node, "_known_years", {2025})
    monkeypatch.setattr(boundary_node, "_known_schools", {"北辰示例科技大学"})
    reply = boundary_node.detect_boundary(
        {
            "scene": "gaokao",
            "input_text": "东海未来理工学院（合成）在示例省·乙历史类2025年招多少人，给出精确数字。",
        }
    )
    assert reply and "没有检索到" in reply


def test_boundary_rejects_unknown_demo_province(monkeypatch):
    monkeypatch.setattr(boundary_node, "_known_years", {2025})
    monkeypatch.setattr(boundary_node, "_known_schools", {"北辰示例科技大学"})
    reply = boundary_node.detect_boundary({"scene": "gaokao", "input_text": "示例省·戊物理类520分能上哪些大学？"})
    assert reply and "示例省·戊" in reply


def test_policy_conclusion_handles_negation_and_paraphrase():
    state = {
        "input_text": "冲稳保怎么分配",
        "knowledge_query": True,
        "rag_chunks": [{"text": "冲稳保是三个档位；少量冲、多数稳、必须有保。真正投档时志愿顺序仍然重要。"}],
    }
    assert _policy_conclusion_issues(state, "冲稳保要均衡，不要全部冲，也不要不保底。") == []
    assert _policy_conclusion_issues(state, "顺序并不重要，随便填。") == ["POLICY_CONCLUSION_CONTRADICTS_EVIDENCE"]
    assert _policy_conclusion_issues(state, "顺序不重要这句话是错的，顺序其实重要。") == []


def test_gate_major_normalization_and_comparison_binding():
    state = {
        "input_text": "示例省·甲历史类515分，软件工程专业能上哪些？",
        "slots": {"province": "示例省·甲", "subject": "历史", "score": 515},
        "data_query_results": {
            "match_schools": [
                {
                    "school_name": "北辰示例科技大学（合成）",
                    "min_score": 514,
                    "year": 2025,
                    "province": "示例省·甲",
                    "subject_type": "历史类",
                    "major_name": "软件工程（合成）",
                },
                {
                    "school_name": "海岳示例师范大学（合成）",
                    "min_score": 511,
                    "year": 2025,
                    "province": "示例省·甲",
                    "subject_type": "历史类",
                    "major_name": "软件工程（合成）",
                },
            ]
        },
    }
    assert (
        _structured_association_issues(
            state,
            "北辰示例科技大学（合成）比海岳示例师范大学（合成）高3分，"
            "北辰示例科技大学（合成）最低514分，海岳示例师范大学（合成）最低511分，软件工程专业可关注。",
        )
        == []
    )
    assert "SCHOOL_SCORE_NOT_BOUND" in _structured_association_issues(
        state,
        "北辰示例科技大学（合成）比海岳示例师范大学（合成）高3分，北辰示例科技大学（合成）最低590分。",
    )


def test_gate_province_subject_clause_level():
    state = {
        "input_text": "示例省·甲历史类515分能上哪些大学？",
        "slots": {"province": "示例省·甲", "subject": "历史", "score": 515},
        "data_query_results": {
            "match_schools": [
                {
                    "school_name": "北辰示例科技大学（合成）",
                    "min_score": 514,
                    "year": 2025,
                    "province": "示例省·甲",
                    "subject_type": "历史类",
                }
            ]
        },
    }
    assert "PROVINCE_SCOPE_MISMATCH" in _structured_association_issues(state, "示例省·乙的北辰示例科技大学最低514分。")
    assert "SUBJECT_SCOPE_MISMATCH" in _structured_association_issues(
        state, "示例省·甲的北辰示例科技大学物理类最低514分。"
    )
