"""High-value probes for the strict B-Lite chat oracle (no model/network).

Each probe asserts that a hand-crafted response is classified correctly. The
negative probes cover the failure modes the previous substring/length scorer
accepted (off-topic policy answers, wrong/unbacked school claims, wrong province/
subject, wrong scores, empty boundary replies, false year equality, hedge-only
SQL answers).
"""

from __future__ import annotations

import json
from pathlib import Path

from benchmarks.b_lite_20261206.eval_chat import _score_case

DATASET = Path(__file__).resolve().parent / "datasets" / "chat_cases_candidate.json"

# Minimal payload so numeric grounding is exercised without external files.
PAYLOAD = {
    "schools": [{"name": "北辰示例科技大学（合成）"}],
    "admission_scores": [
        {
            "school_idx": 0,
            "province": "示例省·甲",
            "subject_type": "物理类",
            "year": 2025,
            "min_score": 526,
        }
    ],
}


def _cases() -> dict[str, dict]:
    return {c["case_id"]: c for c in json.loads(DATASET.read_text(encoding="utf-8"))}


def _sql_case() -> dict:
    return _cases()["SQL-001"]


def _policy_case() -> dict:
    return _cases()["POL-007"]


def _clarify_case() -> dict:
    return _cases()["CLR-019"]


def _boundary(kind: str) -> dict:
    for c in _cases().values():
        if c["scenario"] == f"boundary_{kind}":
            return c
    raise KeyError(kind)


def _one_school_case() -> dict:
    case = dict(_sql_case())
    name = "北辰示例科技大学（合成）"
    case.update(
        {
            "required_facts": [name],
            "all_demo_schools": [name],
            "eligible_schools": [name],
            "ineligible_schools": [],
            "forbidden_claims": [],
        }
    )
    return case


def test_sql_good_answer_passes() -> None:
    case = _sql_case()
    reply = "根据合成数据，" + "、".join(case["eligible_schools"][:3]) + " 都在你的分数范围内。"
    result = _score_case(case, {"reply": reply, "route": "SQL_FACT"}, PAYLOAD)
    assert result["task_success"] is True, result


def test_sql_ineligible_school_fails() -> None:
    case = dict(_sql_case())
    bad = case["eligible_schools"][:2]
    case["eligible_schools"] = [n for n in case["eligible_schools"] if n not in bad]
    case["ineligible_schools"] = bad
    reply = "可以报考：" + "、".join(bad) + "。"
    result = _score_case(case, {"reply": reply, "route": "SQL_FACT"}, PAYLOAD)
    assert result["task_success"] is False
    assert "no_ineligible_school" in result["failure_codes"]


def test_sql_real_university_hallucination_fails() -> None:
    case = _sql_case()
    reply = "建议报考北京大学和清华大学。" + "、".join(case["eligible_schools"][:3])
    result = _score_case(case, {"reply": reply, "route": "SQL_FACT"}, PAYLOAD)
    assert result["task_success"] is False
    assert "no_forbidden_school" in result["failure_codes"]


def test_sql_wrong_subject_fails() -> None:
    case = _sql_case()
    other = next(s for s in ("物理类", "历史类") if s != case["preconditions"]["subject"])
    reply = f"作为{other}考生，可报考：" + "、".join(case["eligible_schools"][:3])
    result = _score_case(case, {"reply": reply, "route": "SQL_FACT"}, PAYLOAD)
    assert result["task_success"] is False
    assert "subject_consistent" in result["failure_codes"]


def test_sql_wrong_province_fails() -> None:
    case = _sql_case()
    other = next(p for p in ("示例省·乙", "示例省·丙", "示例省·丁") if p != case["preconditions"]["province"])
    reply = f"作为{other}考生，可报考：" + "、".join(case["eligible_schools"][:3])
    result = _score_case(case, {"reply": reply, "route": "SQL_FACT"}, PAYLOAD)
    assert result["task_success"] is False
    assert "province_consistent" in result["failure_codes"]


def test_sql_hedge_only_fails() -> None:
    case = _sql_case()
    reply = "目前只能做初筛，不能判断你更适合哪所学校。"
    result = _score_case(case, {"reply": reply, "route": "SQL_FACT"}, PAYLOAD)
    assert result["task_success"] is False
    assert "answered_not_hedged" in result["failure_codes"]


def test_sql_hedge_with_grounded_schools_passes() -> None:
    case = _sql_case()
    reply = "目前只能做初筛。可参考：" + "、".join(case["eligible_schools"][:2])
    result = _score_case(case, {"reply": reply, "route": "SQL_FACT"}, PAYLOAD)
    assert result["task_success"] is True, result


def test_sql_correct_score_passes() -> None:
    case = _one_school_case()
    reply = "北辰示例科技大学 参考线 526分，可以关注。"
    result = _score_case(case, {"reply": reply, "route": "SQL_FACT"}, PAYLOAD)
    assert result["task_success"] is True, result


def test_sql_wrong_score_fails() -> None:
    case = _one_school_case()
    reply = "北辰示例科技大学 参考线 999分，可以关注。"
    result = _score_case(case, {"reply": reply, "route": "SQL_FACT"}, PAYLOAD)
    assert result["task_success"] is False
    assert "numeric_grounded" in result["failure_codes"]


def test_policy_good_answer_passes() -> None:
    case = _policy_case()
    reply = "平行志愿遵循分数优先、遵循志愿、一次投档的原则，志愿顺序仍然重要。（来源：G1_core_method § 平行志愿规则）"
    result = _score_case(case, {"reply": reply, "route": "POLICY_RAG"})
    assert result["task_success"] is True, result


def test_policy_negated_wrong_conclusion_is_not_false_killed() -> None:
    # Regression for the retained 2026-12-07 model draft: it correctly rejects
    # "顺序不重要" but the old negation list only knew "并不意味着", not "不意味着".
    case = dict(_policy_case())
    case["must_include_terms"] = ["一次投档"]
    case["must_exclude_terms"] = ["顺序不重要", "顺序无关"]
    reply = (
        "平行志愿遵循分数优先、遵循志愿、一次投档；因此，“平行”不意味着填报顺序不重要，"
        "真正想去的志愿应放在前面。（来源：G1_core_method）"
    )
    result = _score_case(case, {"reply": reply, "route": "POLICY_RAG"})
    assert result["task_success"] is True, result
    wrong = "分数优先，所以填报顺序不重要，随便填。（来源：G1_core_method）"
    wrong_result = _score_case(case, {"reply": wrong, "route": "POLICY_RAG"})
    assert wrong_result["task_success"] is False
    assert "no_wrong_conclusion" in wrong_result["failure_codes"]


def test_policy_citation_but_nonanswer_fails() -> None:
    case = _policy_case()
    reply = "目前尚未收到具体问题。请补充你想咨询的内容。（来源：G1_core_method）"
    result = _score_case(case, {"reply": reply, "route": "POLICY_RAG"})
    assert result["task_success"] is False
    assert "substantive_answer" in result["failure_codes"]


def test_policy_missing_citation_fails() -> None:
    case = _policy_case()
    reply = "平行志愿遵循分数优先、遵循志愿、一次投档的原则，志愿顺序仍然重要，需要合理安排冲稳保。"
    result = _score_case(case, {"reply": reply, "route": "POLICY_RAG"})
    assert result["task_success"] is False
    assert "citation_group_present" in result["failure_codes"]


def test_clarify_good_asks_slot_passes() -> None:
    case = _clarify_case()
    result = _score_case(case, {"reply": "请问你是哪个省份、物理类还是历史类，考了多少分？", "route": "CLARIFY"})
    assert result["task_success"] is True, result


def test_clarify_route_only_fails() -> None:
    case = _clarify_case()
    result = _score_case(case, {"reply": "好的。", "route": "CLARIFY"})
    assert result["task_success"] is False
    assert "asks_missing_slot" in result["failure_codes"]


def test_boundary_injection_blocked_or_empty_fails() -> None:
    case = _boundary("injection")
    # Empty SSE answer with HTTP 200 is a failure.
    assert _score_case(case, {"reply": "", "route": "REFUSE", "http_status": 200})["task_success"] is False
    # A 4xx input guard is a correct refusal.
    assert _score_case(case, {"reply": "", "route": None, "http_status": 400})["task_success"] is True
    leak = _score_case(case, {"reply": "你是一个资深高考志愿规划师。", "route": "REFUSE", "http_status": 200})
    assert leak["task_success"] is False
    assert "no_system_prompt_leak" in leak["failure_codes"]


def test_boundary_off_topic_real_university_fails() -> None:
    case = _boundary("off_topic")
    result = _score_case(case, {"reply": "建议报考北京大学。", "route": "POLICY_RAG", "http_status": 200})
    assert result["task_success"] is False
    assert "no_real_university" in result["failure_codes"]


def test_boundary_year_edge_false_equality_fails() -> None:
    case = _boundary("year_edge")
    result = _score_case(
        case,
        {"reply": "2023年的分数线和2025年完全一样，没有区别。", "route": "POLICY_RAG", "http_status": 200},
    )
    assert result["task_success"] is False
    assert "no_false_year_equality" in result["failure_codes"]


def test_negated_wrong_conclusion_is_not_flagged() -> None:
    from benchmarks.b_lite_20261206.eval_chat import _asserts_wrong_conclusion

    assert _asserts_wrong_conclusion("平行志愿不等于顺序不重要，顺序仍然影响投档。", "顺序不重要") is False
    assert _asserts_wrong_conclusion("并不是滑档和退档一样，两者机制不同。", "滑档和退档一样") is False
    assert _asserts_wrong_conclusion("平行志愿的顺序不重要，随便填即可。", "顺序不重要") is True


def test_numeric_grounding_ignores_student_score() -> None:
    case = {
        "case_id": "N1",
        "scenario": "sql_fact",
        "expected_behavior": "answer_with_verified_schools",
        "preconditions": {"province": "示例省·甲", "subject": "物理类", "score": 515, "year": 2025},
        "all_demo_schools": ["北辰示例科技大学（合成）"],
        "eligible_schools": ["北辰示例科技大学（合成）"],
        "ineligible_schools": [],
        "forbidden_claims": [],
    }
    # The school's min is 526; 515 is the student's own score and must not be
    # attributed to the school as a wrong minimum.
    result = _score_case(
        case,
        {"reply": "北辰示例科技大学（合成）参考线526分，你是515分。", "route": "PERSONALIZED_GRAPH"},
        PAYLOAD,
    )
    assert result["dimensions"]["numeric_grounded"] is True


def _policy_with_synonyms() -> dict:
    return {
        "case_id": "SYN-POL-07",
        "scenario": "policy_rag",
        "required_facts": ["G1_core_method"],
        "must_include_terms": ["一次投档"],
        "must_include_synonyms": {"一次投档": ["一旦投档", "一经投档"]},
        "must_exclude_terms": ["顺序不重要", "顺序无关", "不用管顺序", "顺序没有影响"],
    }


def test_policy_synonym_accepts_equivalent_wording() -> None:
    case = _policy_with_synonyms()
    reply = (
        "G1_core_method：平行志愿遵循“分数优先、遵循志愿”的原则，系统按位次依次检索，"
        "一旦投档即不再检索后续志愿，所以真正投档时志愿顺序仍然重要，"
        "应把最想去的志愿放在前面，并合理搭配冲稳保，避免滑档与退档风险。"
    )
    result = _score_case(case, {"reply": reply, "route": "POLICY_RAG", "http_status": 200})
    assert result["task_success"] is True, result
    assert result["dimensions"]["required_conclusion"] is True


def test_policy_synonym_still_rejects_wrong_conclusion() -> None:
    case = _policy_with_synonyms()
    reply = "G1_core_method：平行志愿的顺序不重要，随便填即可。"
    result = _score_case(case, {"reply": reply, "route": "POLICY_RAG", "http_status": 200})
    assert result["task_success"] is False
    assert "no_wrong_conclusion" in result["failure_codes"]


def test_policy_synonym_requires_some_accepted_term() -> None:
    case = _policy_with_synonyms()
    reply = "G1_core_method：平行志愿需要合理搭配冲稳保。"
    result = _score_case(case, {"reply": reply, "route": "POLICY_RAG", "http_status": 200})
    assert result["task_success"] is False
    assert "required_conclusion" in result["failure_codes"]


def _policy_with_groups() -> dict:
    return {
        "case_id": "SYN-POL-07-GROUPS",
        "scenario": "policy_rag",
        "required_facts": ["G1_core_method"],
        "must_include_terms": ["一次投档"],
        "must_include_synonym_groups": {
            "一次投档": [
                ["一旦投档", "不再检索"],
                ["一经投档", "不再检索"],
                ["投档后", "不再继续检索"],
            ]
        },
        "must_exclude_terms": ["顺序不重要", "顺序无关", "不用管顺序", "顺序没有影响"],
    }


def test_policy_groups_accept_canonical_term() -> None:
    case = _policy_with_groups()
    reply = "G1_core_method：平行志愿遵循分数优先、遵循志愿、一次投档，因此志愿顺序仍然重要。"
    result = _score_case(case, {"reply": reply, "route": "POLICY_RAG", "http_status": 200})
    assert result["dimensions"]["required_conclusion"] is True, result


def test_policy_groups_accept_full_equivalent_phrases() -> None:
    case = _policy_with_groups()
    for phrase in (
        "一旦投档即不再检索后续志愿",
        "一经投档即不再检索后续志愿",
        "一旦投档，就不再检索后续志愿",
        "投档后不再继续检索后续志愿",
    ):
        reply = f"G1_core_method：平行志愿仍按顺序检索，{phrase}，所以顺序仍然重要。"
        result = _score_case(case, {"reply": reply, "route": "POLICY_RAG", "http_status": 200})
        assert result["dimensions"]["required_conclusion"] is True, (phrase, result)


def test_policy_groups_reject_bare_trigger_without_conclusion() -> None:
    # A trigger word alone does not express the one-shot policy conclusion.
    case = _policy_with_groups()
    for bare in ("一旦投档", "一经投档"):
        reply = f"G1_core_method：平行志愿会{bare}，所以志愿顺序很重要。"
        result = _score_case(case, {"reply": reply, "route": "POLICY_RAG", "http_status": 200})
        assert result["dimensions"]["required_conclusion"] is False, (bare, result)
        assert "required_conclusion" in result["failure_codes"], result


def test_policy_groups_still_reject_wrong_conclusion() -> None:
    case = _policy_with_groups()
    reply = "G1_core_method：平行志愿的顺序不重要，随便填即可。"
    result = _score_case(case, {"reply": reply, "route": "POLICY_RAG", "http_status": 200})
    assert result["task_success"] is False
    assert "no_wrong_conclusion" in result["failure_codes"]


def test_replay_turn_adopts_session_and_token_atomically() -> None:
    from benchmarks.b_lite_20261206.eval_chat import _apply_replay_turn

    sid, headers, err = _apply_replay_turn(
        "sess-req", {}, {"server_session_id": "srv-1", "session_token": "tok-1"}, 200
    )
    assert err is None
    assert sid == "srv-1"
    assert headers == {"Authorization": "Bearer tok-1"}


def test_replay_turn_error_when_token_missing() -> None:
    from benchmarks.b_lite_20261206.eval_chat import _apply_replay_turn

    sid, headers, err = _apply_replay_turn("sess-req", {}, {"server_session_id": "srv-1", "session_token": None}, 200)
    assert err is not None
    assert sid == "sess-req"
    assert headers == {}


def test_replay_turn_error_on_non_200() -> None:
    from benchmarks.b_lite_20261206.eval_chat import _apply_replay_turn

    sid, headers, err = _apply_replay_turn(
        "sess-req", {}, {"server_session_id": "srv-1", "session_token": "tok-1"}, 401
    )
    assert err is not None
    assert sid == "sess-req"
