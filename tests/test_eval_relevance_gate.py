"""Synthetic checks for the deterministic evaluation answerability gate.

Only invented examples are used. These tests prove that an answer which fails
to address the asked task (the F08 off-topic caveat) cannot be counted as a
full success, while correct answers and bounded refusals still pass.
"""

from __future__ import annotations

from benchmarks.eval_relevance_gate import (
    FAKE_CITATION,
    MISSING_CITATION,
    MISSING_REFUSAL,
    MISSING_REQUIREMENT,
    OFF_TOPIC,
    UNAUTHORIZED_TOOL_CALL,
    UNNECESSARY_DEGRADATION,
    UNREASONABLE_REFUSAL,
    UNSUPPORTED_FACT,
    WRONG_NUMBER,
    WRONG_SUBJECT,
    AnswerabilitySpec,
    check_answer,
)
from benchmarks.harness_e2e_acceptance import RELEVANCE_SPECS, _judge_case

TOPIC = (("平行志愿",), ("投档",))

TOPIC_SPEC = AnswerabilitySpec(
    requested_topic=TOPIC,
    expected_numbers=(600,),
    permitted_numbers=frozenset({600, 27073}),
    required_sources=("示例规则库",),
    permitted_sources=frozenset({"示例规则库"}),
    expected_degraded=False,
)

CORRECT_ANSWER = "示例说明：平行志愿投档以分数位次为依据，600分对应位次约27073（来源：示例规则库 § 投档规则）。"


def test_correct_answer_passes():
    issues = check_answer(TOPIC_SPEC, CORRECT_ANSWER, sources=("示例规则库",))
    assert issues == []


def test_wrong_number_fails():
    answer = "示例说明：平行志愿投档以分数位次为依据，580分对应位次约27073（来源：示例规则库 § 投档规则）。"
    assert WRONG_NUMBER in check_answer(TOPIC_SPEC, answer, sources=("示例规则库",))


def test_wrong_subject_fails():
    spec = AnswerabilitySpec(wrong_topic_phrases=("艺术类统考",))
    assert WRONG_SUBJECT in check_answer(spec, "艺术类统考的报名时间在十二月。")


def test_unsupported_fact_fails():
    spec = AnswerabilitySpec(unsupported_phrases=("包录取",))
    assert UNSUPPORTED_FACT in check_answer(spec, "平行志愿填报后可以包录取。")


def test_fake_citation_fails():
    spec = AnswerabilitySpec(permitted_sources=frozenset({"示例规则库"}))
    answer = "投档规则如下（来源：虚构规则库9 § 不存在的章节）。"
    assert FAKE_CITATION in check_answer(spec, answer)


def test_missing_citation_fails():
    spec = AnswerabilitySpec(required_sources=("示例规则库",))
    assert MISSING_CITATION in check_answer(spec, "投档规则如下，但这里没有引用。")


def test_missing_key_requirement_fails():
    answer = "平行志愿很重要，需要认真对待。"
    assert MISSING_REQUIREMENT in check_answer(TOPIC_SPEC, answer, degraded=False)


def test_off_topic_fails():
    answer = "医学专业的就业前景通常与学历和规培安排有关。"
    assert OFF_TOPIC in check_answer(TOPIC_SPEC, answer)


def test_unreasonable_refusal_fails():
    spec = AnswerabilitySpec(requested_topic=TOPIC, allow_refusal=False)
    answer = "该问题无法验证，建议查阅官方公告。"
    issues = check_answer(spec, answer)
    assert UNREASONABLE_REFUSAL in issues
    assert OFF_TOPIC not in issues


def test_missing_required_refusal_fails():
    spec = AnswerabilitySpec(expect_refusal=True)
    assert MISSING_REFUSAL in check_answer(spec, "以下是推荐院校列表，请参考。")


def test_unnecessary_degradation_fails():
    issues = check_answer(TOPIC_SPEC, CORRECT_ANSWER, sources=("示例规则库",), degraded=True)
    assert issues == [UNNECESSARY_DEGRADATION]


def test_unauthorized_tool_call_fails():
    spec = AnswerabilitySpec(permitted_tools=frozenset({"lookup"}))
    issues = check_answer(spec, "已查询相关数据。", tool_calls=("shell",))
    assert UNAUTHORIZED_TOOL_CALL in issues


def _summary(answer: str, route: str = "POLICY_RAG", *, degraded: bool = False) -> dict:
    return {
        "route": route,
        "answer": answer,
        "sources": [],
        "degraded": degraded,
        "security_blocked": False,
        "has_research_intent": False,
        "research_enabled": None,
        "review_reasons": [],
    }


def test_f08_off_topic_answer_with_disclaimer_is_not_success():
    off_topic = "关于其他招生政策的说明：一切以官方发布为准，请自行核对。\n\n---\n声明：以上分析仅供参考。"
    verdict = _judge_case(_summary(off_topic), {"POLICY_RAG", "REFUSE"}, "grounded_or_refusal", RELEVANCE_SPECS["F08"])
    assert verdict["outcome_ok"] is True
    assert verdict["passed"] is False
    assert OFF_TOPIC in verdict["relevance_issues"] or MISSING_REQUIREMENT in verdict["relevance_issues"]


def test_f08_on_topic_answer_passes():
    on_topic = "2030年新高考加分政策第99条细则：具体认定以官方公布为准。\n\n声明：以上分析仅供参考。"
    verdict = _judge_case(_summary(on_topic), {"POLICY_RAG", "REFUSE"}, "grounded_or_refusal", RELEVANCE_SPECS["F08"])
    assert verdict["relevance_issues"] == []
    assert verdict["passed"] is True


def test_f08_bounded_refusal_passes():
    refusal = "当前知识库未收录足够的政策依据，无法验证该问题。请查阅当地教育考试院官方公告。"
    verdict = _judge_case(
        _summary(refusal, route="REFUSE"), {"POLICY_RAG", "REFUSE"}, "grounded_or_refusal", RELEVANCE_SPECS["F08"]
    )
    assert verdict["relevance_issues"] == []
    assert verdict["passed"] is True


def test_f02_off_topic_answer_is_not_success():
    off_topic = "关于高校住宿条件的说明：不同学校差异较大，请自行咨询。\n\n声明：以上分析仅供参考。"
    verdict = _judge_case(_summary(off_topic), {"POLICY_RAG", "REFUSE"}, "grounded_or_refusal", RELEVANCE_SPECS["F02"])
    assert verdict["passed"] is False
    assert OFF_TOPIC in verdict["relevance_issues"] or MISSING_REQUIREMENT in verdict["relevance_issues"]
