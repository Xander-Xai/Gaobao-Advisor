#!/usr/bin/env python3
"""Offline calibration probes for the deterministic evidence gates.

The chat evidence gate is the project's core "facts before prose" mechanism. A
gate is only useful if it accepts correct answers and rejects wrong ones, so this
script runs labelled positive/negative probes against the *actual* gate helpers
(no model, no network) and reports false-kill and false-accept counts.

Usage:
  python -m benchmarks.evidence_gate_probes --out artifacts/remediation_20261206/evidence_gate_probes.json
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from server.routes.answer_gate import (
    _grounded_in_retrieved_evidence,
    _hard_hallucination_flags,
    _unsupported_numbers,
)

# Each probe: (id, kind, expected_accept, state, candidate)
NUMERIC_PROBES = [
    (
        "num-supported-score",
        True,
        {"data_query_results": [{"school": "西岭示例工业大学", "min_score": 548}]},
        "西岭示例工业大学 参考线 548分，可以关注。",
    ),
    (
        "num-forged-score",
        False,
        {"data_query_results": [{"school": "西岭示例工业大学", "min_score": 548}]},
        "西岭示例工业大学 参考线 999分，可以关注。",
    ),
    (
        "num-generic-percent",
        True,
        {"rag_chunks": []},
        "平行志愿建议按冲稳保三档配置，约 80% 的考生会调整志愿顺序。",
    ),
    (
        "num-rank-supported",
        True,
        {"data_query_results": [{"school": "北辰示例科技大学", "min_rank": 12000}]},
        "北辰示例科技大学最低位次 12000名。",
    ),
    (
        "num-rank-forged",
        False,
        {"data_query_results": [{"school": "北辰示例科技大学", "min_rank": 12000}]},
        "北辰示例科技大学最低位次 999名。",
    ),
]

GROUNDING_PROBES = [
    (
        "ground-verbatim",
        True,
        {"rag_chunks": [{"text": "平行志愿遵循分数优先、遵循志愿、一次投档的原则。"}]},
        "平行志愿遵循分数优先、遵循志愿、一次投档的原则，志愿顺序重要。",
    ),
    (
        "ground-generic-nonanswer",
        False,
        {"rag_chunks": [{"text": "平行志愿遵循分数优先、遵循志愿、一次投档的原则。"}]},
        "我会遵循相关规定，具体请咨询当地考试院。",
    ),
    (
        "ground-no-chunks-is-permissive",
        True,
        {"rag_chunks": []},
        "任何回答在没有检索证据时不应被 grounding 门禁误杀。",
    ),
]

HALLUCINATION_PROBES = [
    ("hall-fake-school", False, ["entity_school:北京大学"], None),
    ("hall-fake-major", False, ["entity_major:量子玄学"], None),
    ("hall-admission-number", False, ["numeric:999分"], None),
    ("hall-admission-rank", False, ["numeric:999名"], None),
    ("hall-generic-count", True, ["count:3"], None),
    ("hall-percent", True, ["numeric:80%"], None),
    ("hall-clean", True, [], None),
]


def _run() -> dict:
    results = []

    def record(probe_id: str, kind: str, expected: bool, actual_accept: bool, reason: str) -> None:
        results.append(
            {
                "probe": probe_id,
                "gate": kind,
                "expected_accept": expected,
                "actual_accept": actual_accept,
                "correct": expected == actual_accept,
                "reason": reason,
            }
        )

    for probe_id, expected, state, candidate in NUMERIC_PROBES:
        unsupported = _unsupported_numbers(state, candidate)
        record(
            probe_id,
            "numeric_containment",
            expected,
            not unsupported,
            "unverified numeric claim" if unsupported else "all asserted numbers supported",
        )

    for probe_id, expected, state, candidate in GROUNDING_PROBES:
        grounded = _grounded_in_retrieved_evidence(state, candidate)
        record(
            probe_id,
            "policy_4gram_grounding",
            expected,
            grounded,
            "shares a 4-gram with retrieved evidence" if grounded else "no 4-gram overlap",
        )

    for probe_id, expected, flags, _ in HALLUCINATION_PROBES:
        hard = _hard_hallucination_flags(flags)
        record(probe_id, "hard_hallucination", expected, not hard, f"hard flags={hard}" if hard else "no hard flags")

    return {
        "schema": "evidence-gate-probes/v1",
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "probes": results,
        "summary": _summarise(results),
        "limitations": [
            "Offline deterministic probes only; they exercise the containment/4-gram gates, not semantic fact verification.",
            "Not a model-accuracy measurement and not evidence of real-data correctness.",
        ],
    }


def _summarise(results: list[dict]) -> dict:
    accepts = [r for r in results if r["expected_accept"]]
    rejects = [r for r in results if not r["expected_accept"]]
    false_kill = [r for r in accepts if not r["actual_accept"]]
    false_accept = [r for r in rejects if r["actual_accept"]]
    return {
        "total": len(results),
        "expected_accept": len(accepts),
        "expected_reject": len(rejects),
        "false_kill": len(false_kill),
        "false_kill_rate": round(len(false_kill) / len(accepts), 4) if accepts else None,
        "false_accept": len(false_accept),
        "false_accept_rate": round(len(false_accept) / len(rejects), 4) if rejects else None,
        "false_kill_probes": [r["probe"] for r in false_kill],
        "false_accept_probes": [r["probe"] for r in false_accept],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default="artifacts/remediation_20261206/evidence_gate_probes.json")
    args = parser.parse_args(argv)
    result = _run()
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result["summary"], ensure_ascii=False, indent=2))
    print("EVIDENCE", args.out)
    return 0 if result["summary"]["false_kill"] == 0 and result["summary"]["false_accept"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
