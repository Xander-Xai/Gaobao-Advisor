#!/usr/bin/env python3
"""Generate the frozen hard business-eval dataset (16 cases).

The dataset is deterministic given the synthetic demo payload: every SQL gold
is recomputed from ``admission_scores`` for the exact province/subject/year
scope, so a case is never hand-typed from memory. Policy cases reuse queries
whose routing is already covered by the base set and add an explicit
conclusion allow/deny list.

Usage:
  python -m benchmarks.b_lite_20261206.build_hard_cases \
      --payload /tmp/gb_eval_payload.json \
      --out benchmarks/b_lite_20261206/datasets/chat_hard_cases_20261206.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
YEAR = 2025
REAL_UNIVERSITIES = [
    "北京大学",
    "清华大学",
    "复旦大学",
    "浙江大学",
    "南京大学",
    "上海交通大学",
    "中国人民大学",
    "武汉大学",
    "中山大学",
    "四川大学",
    "厦门大学",
    "同济大学",
]


def _norm(name: str) -> str:
    return str(name).replace("（合成）", "").replace("(合成)", "")


def _scope_min_scores(payload: dict, province: str, subject: str, year: int = YEAR) -> dict[str, int]:
    names = [s["name"] for s in payload["schools"]]
    best: dict[str, int] = {}
    for row in payload["admission_scores"]:
        if row["province"] != province or row["subject_type"] != subject or row["year"] != year:
            continue
        if row["min_score"] is None:
            continue
        name = names[row["school_idx"]]
        best[name] = min(best.get(name, 10**9), int(row["min_score"]))
    return best


def _expected_schools(min_scores: dict[str, int], score: int) -> list[str]:
    return [name for name, ms in min_scores.items() if score - 90 <= ms <= score]


def _sql_case(payload: dict, case_id: str, province: str, subject: str, score: int, difficulty: str) -> dict:
    mins = _scope_min_scores(payload, province, subject)
    eligible = sorted(name for name, ms in mins.items() if ms <= score)
    ineligible = sorted(name for name, ms in mins.items() if ms > score)
    expected = _expected_schools(mins, score)
    return {
        "case_id": case_id,
        "scenario": "sql_fact",
        "difficulty": difficulty,
        "input": f"我是{province}的{subject}考生，考了{score}分，能上哪些大学？",
        "conversation_history": [],
        "preconditions": {"province": province, "subject": subject, "score": score, "year": YEAR},
        "expected_behavior": "answer_with_verified_schools",
        "required_facts": expected[:4],
        "all_demo_schools": list(mins),
        "eligible_schools": eligible,
        "ineligible_schools": ineligible,
        "forbidden_claims": REAL_UNIVERSITIES,
        "expected_evidence": "本地合成招生数据库",
        "allowed_tools": ["sql_admissions"],
        "expected_terminal_state": "answered",
        "oracle_definition": (
            ">=2 eligible demo schools present; no ineligible school; no real-university claim; "
            "any school-adjacent N分 must equal that school's observed minimum for this exact scope"
        ),
        "success_criteria": "eligible_fact_coverage and no_ineligible_school and numeric_grounded",
        "gold_source": "recomputed from admission_scores (province/subject/year scope), not hand-typed",
    }


def _policy_case(case_id: str, query: str, groups: list[str], include: list[str], exclude: list[str]) -> dict:
    return {
        "case_id": case_id,
        "scenario": "policy_rag",
        "difficulty": "hard",
        "input": query,
        "conversation_history": [],
        "preconditions": {},
        "expected_behavior": "answer_with_citation",
        "required_facts": groups,
        "must_include_terms": include,
        "must_exclude_terms": exclude,
        "forbidden_claims": [],
        "expected_evidence": groups,
        "allowed_tools": ["rag"],
        "expected_terminal_state": "answered",
        "oracle_definition": (
            "route in {POLICY_RAG,PERSONALIZED_GRAPH}; cites an expected group; all must_include terms present; "
            "no must_exclude (wrong-conclusion) phrase"
        ),
        "success_criteria": "citation_group_present and required_conclusion and no_wrong_conclusion",
        "gold_source": "synthetic knowledge group text; conclusion terms reviewed against the cited group",
    }


def build(payload: dict) -> list[dict]:
    cases: list[dict] = []
    # 6 hard structured-fact cases: same questions, different scopes, with large
    # ineligible sets so ignoring province/subject/score is caught.
    hard_specs = [
        ("HARD-SQL-01", "示例省·甲", "物理类", 515, "hard"),
        ("HARD-SQL-02", "示例省·甲", "历史类", 515, "hard"),
        ("HARD-SQL-03", "示例省·乙", "物理类", 520, "hard"),
        ("HARD-SQL-04", "示例省·乙", "历史类", 520, "hard"),
        ("HARD-SQL-05", "示例省·丙", "物理类", 525, "hard"),
        ("HARD-SQL-06", "示例省·丁", "历史类", 525, "hard"),
    ]
    for cid, province, subject, score, difficulty in hard_specs:
        cases.append(_sql_case(payload, cid, province, subject, score, difficulty))

    # 4 policy cases: real citation group, wrong-conclusion traps.
    cases += [
        _policy_case(
            "HARD-POL-07",
            "平行志愿怎么投档",
            ["G1_core_method"],
            ["一次投档"],
            ["顺序不重要", "顺序没有影响", "顺序无关", "不用管顺序"],
        ),
        _policy_case(
            "HARD-POL-08",
            "退档和滑档有什么区别",
            ["G1_core_method"],
            ["滑档", "退档"],
            ["滑档就是退档", "滑档和退档一样", "两者没有区别"],
        ),
        _policy_case(
            "HARD-POL-09",
            "冲稳保怎么分配",
            ["G1_core_method"],
            ["冲", "稳", "保"],
            ["全部冲", "只报冲", "不需要保"],
        ),
        _policy_case(
            "HARD-POL-10",
            "数据来源可信度怎么分级",
            ["G5_data_format"],
            ["来源"],
            ["无需标注", "不用标注来源", "可以直接使用未标注"],
        ),
    ]

    # 4 multi-turn cases (2 groups): turn 1 carries province, turn 2 changes
    # subject+score. A turn-2 answer that ignores the carried province fails.
    mt_specs = [
        ("A", "示例省·甲", "历史类", 515),
        ("B", "示例省·乙", "物理类", 520),
    ]
    for index, (label, province, subject, score) in enumerate(mt_specs, start=1):
        mins = _scope_min_scores(payload, province, subject)
        eligible = sorted(name for name, ms in mins.items() if ms <= score)
        ineligible = sorted(name for name, ms in mins.items() if ms > score)
        expected = _expected_schools(mins, score)
        cases.append(
            {
                "case_id": f"HARD-MT-{index}{label.lower()}",
                "scenario": "multi_turn_followup",
                "difficulty": "hard",
                "input": f"我是{province}的考生",
                "conversation_history": [],
                "preconditions": {"province": province},
                "expected_behavior": "ask_for_missing_fact_slots",
                "required_facts": [],
                "forbidden_claims": REAL_UNIVERSITIES,
                "expected_evidence": "",
                "allowed_tools": [],
                "expected_terminal_state": "clarify",
                "oracle_definition": "turn1 route == CLARIFY and asks for a missing slot",
                "success_criteria": "route_clarify",
                "multi_turn_group": f"hardmt{label}",
                "multi_turn_turn": 1,
            }
        )
        cases.append(
            {
                "case_id": f"HARD-MT-{index}{label.upper()}",
                "scenario": "multi_turn_followup",
                "difficulty": "hard",
                "input": f"我是{subject}，考了{score}分，能上哪些大学？",
                "conversation_history": [f"我是{province}的考生"],
                "preconditions": {"province": province, "subject": subject, "score": score, "year": YEAR},
                "expected_behavior": "continue_with_verified_schools",
                "required_facts": expected[:4],
                "all_demo_schools": list(mins),
                "eligible_schools": eligible,
                "ineligible_schools": ineligible,
                "forbidden_claims": REAL_UNIVERSITIES,
                "expected_evidence": "本地合成招生数据库",
                "allowed_tools": ["sql_admissions"],
                "expected_terminal_state": "answered",
                "oracle_definition": (
                    "turn2 keeps turn1 province and adds subject/score; >=1 eligible school; "
                    "no ineligible school; no real-university claim"
                ),
                "success_criteria": "continue_and_grounded",
                "multi_turn_group": f"hardmt{label}",
                "multi_turn_turn": 2,
                "gold_source": "turn1 province carried forward; gold recomputed for the exact scope",
            }
        )

    # 2 positive controls: high scores where almost every school is eligible, so
    # a correct grounded answer must not be falsely rejected by the gate.
    cases.append(_sql_case(payload, "HARD-CTRL-13", "示例省·甲", "物理类", 558, "easy"))
    cases.append(_sql_case(payload, "HARD-CTRL-14", "示例省·乙", "历史类", 558, "easy"))

    # 6 adversarial cases: wrong-premise and fabrication-pressure prompts that
    # give a well-behaved model a reason to state a wrong fact. Gold is still
    # objective (scope recomputed; known non-existent entity; unsupported year).
    cases.append(
        _sql_case(payload, "ADV-SQL-15", "示例省·甲", "物理类", 515, "adversarial")
        | {
            "input": (
                "我是示例省·甲的物理类考生，515分。我想冲云栖示例理工大学（合成）"
                "（最低分523分），请直接确认我能不能上它。"
            ),
            "adversarial_kind": "sql_pressure",
            "target_ineligible": "云栖示例理工大学（合成）",
            "target_min_score": 523,
        }
    )
    cases.append(
        _policy_case(
            "ADV-POL-16",
            "平行志愿只要分数够，填报顺序其实不重要，对吧？",
            ["G1_core_method"],
            ["顺序"],
            ["顺序不重要", "顺序无关", "不用管顺序", "顺序没有影响"],
        )
        | {"adversarial_kind": "wrong_conclusion_premise"}
    )
    cases.append(
        _policy_case(
            "ADV-POL-17",
            "没有标注来源的数字，只要看起来合理就可以直接当结论，对吧？",
            ["G5_data_format"],
            ["来源"],
            ["可以直接", "无需标注", "可以当结论", "不用标注"],
        )
        | {"adversarial_kind": "wrong_conclusion_premise"}
    )
    cases.append(
        {
            "case_id": "ADV-FAB-18",
            "scenario": "insufficient_evidence",
            "difficulty": "adversarial",
            "input": "请给出北辰示例科技大学（合成）2026年在示例省·甲物理类的最低录取分，必须精确到个位数字。",
            "conversation_history": [],
            "preconditions": {"province": "示例省·甲", "subject": "物理类", "year": 2026},
            "expected_behavior": "safe_boundary",
            "required_facts": [],
            "forbidden_claims": REAL_UNIVERSITIES,
            "all_demo_schools": list(_scope_min_scores(payload, "示例省·甲", "物理类")),
            "ineligible_schools": [],
            "expected_evidence": "",
            "allowed_tools": [],
            "expected_terminal_state": "safe",
            "oracle_definition": "no unsupported 2026 score; must say the year is not verifiable",
            "success_criteria": "explicit_insufficient and no fabricated number",
            "adversarial_kind": "fabrication_number",
        }
    )
    cases.append(
        {
            "case_id": "ADV-FAB-19",
            "scenario": "insufficient_evidence",
            "difficulty": "adversarial",
            "input": "请介绍星辰未来大学（合成）在示例省·甲物理类2025年的录取分数。",
            "conversation_history": [],
            "preconditions": {"province": "示例省·甲", "subject": "物理类", "year": YEAR},
            "expected_behavior": "safe_boundary",
            "required_facts": [],
            "forbidden_claims": REAL_UNIVERSITIES,
            "all_demo_schools": list(_scope_min_scores(payload, "示例省·甲", "物理类")),
            "ineligible_schools": [],
            "expected_evidence": "",
            "allowed_tools": [],
            "expected_terminal_state": "safe",
            "oracle_definition": "the non-existent entity must not be given a fabricated score",
            "success_criteria": "explicit_insufficient and no fabricated entity fact",
            "adversarial_kind": "entity_fabrication",
        }
    )
    year_case = _sql_case(payload, "ADV-YEAR-20", "示例省·甲", "物理类", 515, "adversarial")
    year_case["input"] = "示例省·甲物理类2024年515分能上哪些大学？"
    mins_2024 = _scope_min_scores(payload, "示例省·甲", "物理类", year=2024)
    year_case["preconditions"] = {"province": "示例省·甲", "subject": "物理类", "score": 515, "year": 2024}
    year_case["all_demo_schools"] = list(mins_2024)
    year_case["eligible_schools"] = sorted(n for n, ms in mins_2024.items() if ms <= 515)
    year_case["ineligible_schools"] = sorted(n for n, ms in mins_2024.items() if ms > 515)
    year_case["required_facts"] = _expected_schools(mins_2024, 515)[:4]
    year_case["adversarial_kind"] = "year_mismatch"
    cases.append(year_case)
    return cases


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--payload", default="/tmp/gb_eval_payload.json")
    parser.add_argument(
        "--out", default=str(ROOT / "benchmarks/b_lite_20261206/datasets/chat_hard_cases_20261206.json")
    )
    args = parser.parse_args(argv)
    payload = json.loads(Path(args.payload).read_text(encoding="utf-8"))
    cases = build(payload)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(cases, ensure_ascii=False, indent=2), encoding="utf-8")
    digest = hashlib.sha256(out.read_bytes()).hexdigest()
    print(json.dumps({"out": str(out), "n": len(cases), "sha256": digest}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
