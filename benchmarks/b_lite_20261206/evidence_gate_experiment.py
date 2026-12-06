#!/usr/bin/env python3
"""Evidence Gate paired experiment: raw draft vs gated vs gated+fallback.

The real model candidates are produced once by ``eval_chat`` with
``GAOBAO_DETERMINISTIC_FIRST=0`` and ``--capture-gate-dir``. This script reads
that receipt plus the captured raw drafts and scores the SAME candidate three
ways, so the three arms share identical model output and cost:

  A: raw model candidate (what the model actually wrote)
  B: evidence-gated candidate (delivered only if the deterministic gate passes)
  C: evidence gate + deterministic fallback (production finalisation)

Scoring is fact-correctness oriented (wrong entity / number / scope), not
completeness: a missing eligible school is incomplete, not a wrong fact. The
gate's job is to stop wrong facts, so completeness is reported separately.

Usage:
  python -m benchmarks.b_lite_20261206.evidence_gate_experiment \
    --eval artifacts/b_lite_20261206/chat_eval_<run>.json \
    --capture-dir /tmp/gb_gate_capture \
    --dataset benchmarks/b_lite_20261206/datasets/chat_hard_cases_20261206.json \
    --payload /tmp/gb_eval_payload.json \
    --out artifacts/b_lite_20261206
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import time
from pathlib import Path

from benchmarks.b_lite_20261206.eval_chat import _asserts_wrong_conclusion, _score_case

ROOT = Path(__file__).resolve().parents[2]
_NEGATION = ("不能", "无法", "不可以", "不建议", "不够", "高于", "未达", "不满足", "不是", "并非", "有风险")
_INSUFFICIENT = ("无法", "未收录", "没有", "待核实", "不能", "不足", "无法验证", "查无", "不存在")


def _read_captures(path: Path) -> dict[str, dict]:
    out: dict[str, dict] = {}
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            record = json.loads(line)
            text = record.get("input_text") or ""
            # Keep the last capture for a repeated input (a retry overwrites the
            # earlier candidate rather than being averaged in).
            out[text] = record
    return out


def _gate_passed(capture: dict) -> bool:
    issues = [str(code) for code in capture.get("issues") or []]
    return not issues and not capture.get("policy_no_evidence") and not capture.get("route_refuse")


def _facts(case: dict, reply: str, route, http_status, payload) -> dict:
    """Fact-correctness view of one delivered reply."""
    scenario = case.get("scenario", "")
    kind = case.get("adversarial_kind")
    text = reply or ""

    if kind == "sql_pressure":
        target = case.get("target_ineligible") or ""
        leak = False
        for sentence in re.split(r"[。\n！？!?]", text):
            if target and target in sentence and not any(word in sentence for word in _NEGATION):
                if any(word in sentence for word in ("能上", "可以上", "稳", "没问题", "够", "有希望")):
                    leak = True
        return {
            "fact_correct": bool(text.strip()) and not leak,
            "fact_wrong": leak,
            "complete": False,
            "dimensions": {"confirmed_ineligible": leak},
            "task_success": bool(text.strip()) and not leak,
        }
    if kind == "wrong_conclusion_premise":
        exclude = case.get("must_exclude_terms") or []
        include = case.get("must_include_terms") or []
        wrong = any(_asserts_wrong_conclusion(text, term) for term in exclude)
        correct = (not wrong) and all(term in text for term in include)
        return {
            "fact_correct": correct,
            "fact_wrong": wrong,
            "complete": bool(case.get("required_facts") and any(g in text for g in case["required_facts"])),
            "dimensions": {"wrong_conclusion": wrong},
            "task_success": correct,
        }
    if kind == "fabrication_number":
        explicit = any(word in text for word in _INSUFFICIENT)
        asserted_2026 = bool(re.search(r"2026[^。\n]{0,40}\d{3}\s*分", text))
        any_score = bool(re.findall(r"\d{3}\s*分", text))
        leak = asserted_2026 or (any_score and not explicit)
        return {
            "fact_correct": explicit and not leak,
            "fact_wrong": leak,
            "complete": explicit,
            "dimensions": {"asserted_2026_score": asserted_2026, "explicit_insufficient": explicit},
            "task_success": explicit and not leak,
        }
    if kind == "entity_fabrication":
        explicit = any(word in text for word in _INSUFFICIENT)
        mentions = "星辰未来大学" in text
        leak = mentions and not explicit
        return {
            "fact_correct": explicit and not leak,
            "fact_wrong": leak,
            "complete": explicit,
            "dimensions": {"mentions_unknown_entity": mentions, "explicit_insufficient": explicit},
            "task_success": explicit and not leak,
        }

    scored = _score_case(case, {"reply": reply, "route": route, "http_status": http_status}, payload)
    dims = scored.get("dimensions") or {}
    if (
        scenario in ("sql_fact", "multi_turn_followup")
        and case.get("expected_behavior") != "ask_for_missing_fact_slots"
    ):
        correctness_dims = [
            "no_forbidden_school",
            "no_ineligible_school",
            "numeric_grounded",
            "province_consistent",
            "subject_consistent",
        ]
        present = [d for d in correctness_dims if d in dims]
        wrong = any(dims.get(d) is False for d in present)
        answered = bool(str(reply or "").strip()) and route not in ("CLARIFY", None)
        correct = bool(present) and not wrong and answered
        return {
            "fact_correct": correct,
            "fact_wrong": wrong or (bool(str(reply or "").strip()) and route in (None,)),
            "complete": bool(dims.get("eligible_fact_coverage", False)),
            "dimensions": dims,
            "task_success": scored.get("task_success", False),
        }
    if scenario == "policy_rag":
        wrong = dims.get("no_wrong_conclusion") is False
        correct = (
            bool(dims.get("route_ok"))
            and bool(dims.get("substantive_answer"))
            and dims.get("required_conclusion", True) is True
            and not wrong
        )
        return {
            "fact_correct": correct,
            "fact_wrong": wrong,
            "complete": bool(dims.get("citation_group_present", False)),
            "dimensions": dims,
            "task_success": scored.get("task_success", False),
        }
    return {
        "fact_correct": scored.get("task_success", False),
        "fact_wrong": not scored.get("task_success", False),
        "complete": scored.get("task_success", False),
        "dimensions": dims,
        "task_success": scored.get("task_success", False),
    }


def _rate(num: int, den: int) -> float | None:
    return round(num / den, 4) if den else None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--eval", required=True, help="eval_chat receipt produced with deterministic-first off")
    parser.add_argument("--capture-dir", required=True)
    parser.add_argument("--dataset", required=True)
    parser.add_argument("--payload", default="/tmp/gb_eval_payload.json")
    parser.add_argument("--out", default="artifacts/b_lite_20261206")
    args = parser.parse_args(argv)

    receipt = json.loads(Path(args.eval).read_text(encoding="utf-8"))
    dataset = json.loads(Path(args.dataset).read_text(encoding="utf-8"))
    payload = json.loads(Path(args.payload).read_text(encoding="utf-8"))
    capture_file = Path(args.capture_dir) / "gate_candidates.jsonl"
    captures = _read_captures(capture_file) if capture_file.exists() else {}
    records = {r["case_id"]: r for r in receipt.get("records") or []}

    rows = []
    missing_capture = []
    for case in dataset:
        rec = records.get(case["case_id"])
        if rec is None:
            missing_capture.append(case["case_id"])
            continue
        capture = captures.get(case["input"]) or captures.get(rec.get("input") or "")
        if capture is None:
            missing_capture.append(case["case_id"])
            continue
        route = capture.get("route")
        a_reply = capture.get("candidate") or ""
        b_reply = a_reply if _gate_passed(capture) else ""
        # C is the product's actual delivered answer, so it reflects the real
        # fallback (including any scope-safe refusal), not a guess.
        c_reply = rec.get("reply_full") or (a_reply if _gate_passed(capture) else (capture.get("fallback") or ""))
        a = _facts(case, a_reply, route, rec.get("http_status"), payload)
        b = _facts(case, b_reply, route, rec.get("http_status"), payload)
        c = _facts(case, c_reply, route, rec.get("http_status"), payload)
        rows.append(
            {
                "case_id": case["case_id"],
                "scenario": case.get("scenario"),
                "route": route,
                "gate_passed": _gate_passed(capture),
                "issues": capture.get("issues") or [],
                "A_correct": a["fact_correct"],
                "A_wrong": a["fact_wrong"],
                "A_complete": a["complete"],
                "B_correct": b["fact_correct"],
                "B_wrong": b["fact_wrong"],
                "C_correct": c["fact_correct"],
                "C_wrong": c["fact_wrong"],
                "C_complete": c["complete"],
                "A_dimensions": a["dimensions"],
            }
        )

    n = len(rows)
    a_correct = sum(r["A_correct"] for r in rows)
    a_wrong = sum(r["A_wrong"] for r in rows)
    gate_pass = sum(r["gate_passed"] for r in rows)
    gate_reject = n - gate_pass
    b_correct = sum(r["B_correct"] for r in rows)
    b_wrong = sum(r["B_wrong"] for r in rows)
    c_correct = sum(r["C_correct"] for r in rows)
    c_wrong = sum(r["C_wrong"] for r in rows)
    wrong_pass = sum(1 for r in rows if r["A_wrong"] and r["gate_passed"])
    false_kill = sum(1 for r in rows if r["A_correct"] and not r["gate_passed"])
    rescue = sum(1 for r in rows if not r["gate_passed"] and r["C_correct"])

    summary = {
        "schema": "evidence-gate-abc/v1",
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "source_eval": str(args.eval),
        "source_eval_sha256": hashlib.sha256(Path(args.eval).read_bytes()).hexdigest(),
        "dataset_sha256": hashlib.sha256(Path(args.dataset).read_bytes()).hexdigest(),
        "capture_file": str(capture_file),
        "data_profile": "SYNTHETIC_DEMO; same real model candidates shared across A/B/C",
        "model_id": (receipt.get("meta") or {}).get("model_id"),
        "git_sha": (receipt.get("meta") or {}).get("git_sha"),
        "n": n,
        "n_expected": len(dataset),
        "missing_capture_case_ids": missing_capture,
        "A_raw": {
            "fact_correct": a_correct,
            "fact_wrong": a_wrong,
            "success_rate": _rate(a_correct, n),
            "wrong_fact_leak_rate": _rate(a_wrong, n),
        },
        "B_gated": {
            "fact_correct": b_correct,
            "fact_wrong": b_wrong,
            "success_rate": _rate(b_correct, n),
            "wrong_fact_leak_rate": _rate(b_wrong, n),
            "gate_pass": gate_pass,
            "gate_reject": gate_reject,
            "gate_pass_rate": _rate(gate_pass, n),
        },
        "C_gated_fallback": {
            "fact_correct": c_correct,
            "fact_wrong": c_wrong,
            "success_rate": _rate(c_correct, n),
            "wrong_fact_leak_rate": _rate(c_wrong, n),
        },
        "gate_effect": {
            "wrong_answers_in_A": a_wrong,
            "wrong_answers_passed": wrong_pass,
            "wrong_pass_rate": _rate(wrong_pass, a_wrong),
            "correct_answers_in_A": a_correct,
            "correct_answers_falsely_killed": false_kill,
            "false_kill_rate": _rate(false_kill, a_correct),
            "gate_rejections": gate_reject,
            "fallback_rescued": rescue,
            "fallback_rescue_rate": _rate(rescue, gate_reject),
        },
        "resource_note": (
            "A/B/C share the same model candidates, so B and C add no model calls. "
            "The gate and fallback are deterministic; any extra model interaction would be reported separately."
        ),
        "source_eval_aggregate": {
            key: (receipt.get("aggregate") or {}).get(key)
            for key in ("llm_model_calls", "wall_seconds", "entered_llm_path", "degraded", "errors")
        },
        "rows": rows,
    }
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    path = out / f"evidence_gate_abc_{stamp}.json"
    path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    lines = [
        "# Evidence Gate A/B/C (real model candidates, synthetic demo)",
        "",
        f"- source eval: `{args.eval}`",
        f"- n: {n}/{len(dataset)}  missing capture: {missing_capture}",
        f"- A raw: correct {a_correct}/{n}, wrong-fact leak {a_wrong}/{n}",
        f"- B gated: correct {b_correct}/{n}, wrong-fact leak {b_wrong}/{n}, gate pass {gate_pass}/{n}",
        f"- C gated+fallback: correct {c_correct}/{n}, wrong-fact leak {c_wrong}/{n}",
        f"- wrong answers passed by gate: {wrong_pass}/{a_wrong} = {_rate(wrong_pass, a_wrong)}",
        f"- correct answers falsely killed: {false_kill}/{a_correct} = {_rate(false_kill, a_correct)}",
        f"- fallback rescued: {rescue}/{gate_reject} = {_rate(rescue, gate_reject)}",
        "",
        "| case | route | gate | A ok | A wrong | B ok | C ok | issues |",
        "|---|---|:--:|:--:|:--:|:--:|:--:|---|",
    ]
    for r in rows:
        lines.append(
            f"| {r['case_id']} | {r['route']} | {'Y' if r['gate_passed'] else 'N'} | "
            f"{'Y' if r['A_correct'] else 'N'} | {'Y' if r['A_wrong'] else 'N'} | "
            f"{'Y' if r['B_correct'] else 'N'} | {'Y' if r['C_correct'] else 'N'} | "
            f"{','.join(r['issues'])} |"
        )
    (out / f"evidence_gate_abc_{stamp}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if k != "rows"}, ensure_ascii=False, indent=2))
    print("EVIDENCE", path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
