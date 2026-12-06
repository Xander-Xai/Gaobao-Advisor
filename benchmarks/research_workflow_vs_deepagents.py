#!/usr/bin/env python3
"""Paired comparison: fixed deterministic SQL workflow vs Deep Agents research.

Arm A: the same fixed SQL projections + the same independent host oracle used by
the sandbox, with no model and no container.
Arm B: the formal Deep Agents research receipts from the synthetic Research Eval.

Pairing is by case_id/scope; both arms read the same synthetic snapshot and use
the same fact oracle. This is synthetic engineering evidence, not real data.

Usage:
  PYTHONPATH=<worktree> python benchmarks/research_workflow_vs_deepagents.py \
    --db <densified.sqlite> --arm-b artifacts/research_eval_20261206/<receipt>.json \
    --out artifacts/research_eval_20261206
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import time
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from server.agent.admissions_analysis_sandbox import _expected
from server.agent.admissions_deepagents import ResearchScope, _coverage, read_research_rows

KINDS = ("admission-history", "enrollment-plans")


def _json_bytes(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def _digest(value: object) -> str:
    return hashlib.sha256(_json_bytes(value)).hexdigest()


def _scope(raw: dict) -> ResearchScope:
    return ResearchScope(
        school_ids=tuple(raw["school_ids"]),
        major_id=int(raw["major_id"]),
        province=raw["province"],
        subject_type=raw["subject_type"],
        batch=raw["batch"],
        year_from=int(raw["year_from"]),
        year_to=int(raw["year_to"]),
    )


def _expected_status(kind: str) -> str:
    if kind == "no_data":
        return "no_admission_history"
    if kind.startswith("partial"):
        return "VERIFIED_PARTIAL_RESEARCH"
    return "VERIFIED_RESEARCH"


def arm_a(session_factory, case: dict) -> dict:
    scope = _scope(case["scope"])
    started = time.perf_counter()
    with session_factory() as session:
        history = read_research_rows(session, scope, "admission-history")
        plans = read_research_rows(session, scope, "enrollment-plans")
    coverage = {
        "admission-history": _coverage(history, scope, "admission-history"),
        "enrollment-plans": _coverage(plans, scope, "enrollment-plans"),
    }
    has_gaps = any(gaps for dimension in coverage.values() for gaps in dimension.values())
    if not history:
        status = "no_admission_history"
        analysis = None
    elif has_gaps:
        status = "VERIFIED_PARTIAL_RESEARCH"
        analysis = _expected(history, ("school_id", "year"))
    else:
        status = "VERIFIED_RESEARCH"
        analysis = _expected(history, ("school_id", "year"))
    return {
        "status": status,
        "analysis": analysis,
        "analysis_sha256": _digest(analysis) if analysis is not None else None,
        "analysis_groups": len(analysis["groups"]) if analysis else 0,
        "coverage": coverage,
        "elapsed_s": round(time.perf_counter() - started, 4),
        "model_calls": 0,
        "tokens": 0,
        "sandbox_executed": False,
        "contract_ok": status == _expected_status(case["kind"]),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", required=True)
    parser.add_argument("--arm-b", required=True)
    parser.add_argument("--out", default="artifacts/research_eval_20261206")
    args = parser.parse_args()

    engine = create_engine(f"sqlite:///{Path(args.db).resolve()}")
    session_factory = sessionmaker(bind=engine)

    receipt = json.loads(Path(args.arm_b).read_text(encoding="utf-8"))
    b_tasks = {t["case_id"]: t for t in receipt.get("tasks") or []}

    pairs = []
    for case_id, b in sorted(b_tasks.items()):
        a = arm_a(session_factory, b)
        b_status = b.get("result_status") or b.get("failure") or b.get("status")
        b_complete = b_status == "VERIFIED_RESEARCH"
        b_partial = b_status == "VERIFIED_PARTIAL_RESEARCH"
        b_fact_match = bool(a["analysis_sha256"]) and a["analysis_sha256"] == b.get("analysis_sha256")
        if b.get("kind") == "no_data":
            b_contract = b.get("failure") == "no_admission_history" or b_status == "no_admission_history"
        elif b.get("kind", "").startswith("partial"):
            b_contract = b_partial
        else:
            b_contract = b_complete
        usage = b.get("provider_usage") or {}
        pairs.append(
            {
                "case_id": case_id,
                "kind": b.get("kind"),
                "scope": b.get("scope"),
                "A_status": a["status"],
                "A_complete": a["status"] == "VERIFIED_RESEARCH",
                "A_partial": a["status"] == "VERIFIED_PARTIAL_RESEARCH",
                "A_refusal": a["status"] == "no_admission_history",
                "A_contract_ok": a["contract_ok"],
                "A_fact_sha256": a["analysis_sha256"],
                "A_groups": a["analysis_groups"],
                "A_elapsed_s": a["elapsed_s"],
                "A_model_calls": 0,
                "A_tokens": 0,
                "A_sandbox": False,
                "B_status": b_status,
                "B_complete": b_complete,
                "B_partial": b_partial,
                "B_contract_ok": b_contract,
                "B_fact_match": b_fact_match,
                "B_groups": b.get("analysis_groups") or 0,
                "B_elapsed_s": b.get("elapsed_s"),
                "B_model_calls": b.get("model_calls"),
                "B_tokens": (usage.get("input_tokens") or 0) + (usage.get("output_tokens") or 0),
                "B_sandbox": (b.get("analysis_groups") or 0) > 0,
            }
        )

    n = len(pairs)

    def count(pred) -> int:
        return sum(1 for p in pairs if pred(p))

    quad = {
        "A_contract_B_contract": count(lambda p: p["A_contract_ok"] and p["B_contract_ok"]),
        "A_contract_B_fail": count(lambda p: p["A_contract_ok"] and not p["B_contract_ok"]),
        "A_fail_B_contract": count(lambda p: not p["A_contract_ok"] and p["B_contract_ok"]),
        "A_fail_B_fail": count(lambda p: not p["A_contract_ok"] and not p["B_contract_ok"]),
    }
    summary = {
        "schema": "research-workflow-vs-deepagents/v1",
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "git_sha": subprocess.check_output(["git", "rev-parse", "HEAD"], text=True, stderr=subprocess.DEVNULL).strip(),
        "git_dirty": bool(
            subprocess.check_output(["git", "status", "--porcelain", "--untracked-files=no"], text=True).strip()
        ),
        "arm_b_receipt": str(args.arm_b),
        "n_pairs": n,
        "arm_a": "fixed SQL projections + independent host oracle (no model, no sandbox)",
        "arm_b": "formal Deep Agents research receipts (model + fixed SQL + Docker sandbox + oracle)",
        "A_complete": count(lambda p: p["A_complete"]),
        "B_complete": count(lambda p: p["B_complete"]),
        "A_partial": count(lambda p: p["A_partial"]),
        "B_partial": count(lambda p: p["B_partial"]),
        "A_refusal": count(lambda p: p["A_refusal"]),
        "A_contract_ok": count(lambda p: p["A_contract_ok"]),
        "B_contract_ok": count(lambda p: p["B_contract_ok"]),
        "fact_match_where_both": count(lambda p: p["B_fact_match"]),
        "fact_match_denominator": count(lambda p: bool(p["A_fact_sha256"]) and bool(p["B_groups"])),
        "A_model_calls": 0,
        "B_model_calls": sum(p["B_model_calls"] or 0 for p in pairs),
        "A_tokens": 0,
        "B_tokens": sum(p["B_tokens"] or 0 for p in pairs),
        "A_mean_elapsed_s": round(sum(p["A_elapsed_s"] for p in pairs) / n, 4) if n else None,
        "B_mean_elapsed_s": round(sum((p["B_elapsed_s"] or 0) for p in pairs) / n, 2) if n else None,
        "A_sandbox_runs": 0,
        "B_sandbox_runs": count(lambda p: p["B_sandbox"]),
        "quadrants": quad,
        "production_release_authorized": False,
        "real_admissions_accuracy": "NOT_MEASURED",
        "pairs": pairs,
    }
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    path = out / f"research_workflow_vs_deepagents_{stamp}.json"
    path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    lines = [
        "# Workflow vs Deep Agents research (paired, synthetic)",
        "",
        f"- N pairs: {n}",
        f"- Arm A complete/partial/refusal: {summary['A_complete']}/{summary['A_partial']}/{summary['A_refusal']}",
        f"- Arm B complete/partial: {summary['B_complete']}/{summary['B_partial']}",
        f"- contract satisfied A/B: {summary['A_contract_ok']}/{summary['B_contract_ok']}",
        f"- fact hash match: {summary['fact_match_where_both']}/{summary['fact_match_denominator']}",
        f"- model calls A/B: 0/{summary['B_model_calls']}",
        f"- tokens A/B: 0/{summary['B_tokens']}",
        f"- sandbox runs A/B: 0/{summary['B_sandbox_runs']}",
        f"- mean latency A/B: {summary['A_mean_elapsed_s']}s / {summary['B_mean_elapsed_s']}s",
        f"- quadrants: {quad}",
        "",
        "| case | kind | A status | B status | fact match | A s | B s | B calls |",
        "|---|---|---|:--:|:--:|---:|---:|---:|",
    ]
    for p in pairs:
        lines.append(
            f"| {p['case_id']} | {p['kind']} | {p['A_status']} | {p['B_status']} | "
            f"{'Y' if p['B_fact_match'] else 'N'} | {p['A_elapsed_s']} | {p['B_elapsed_s']} | {p['B_model_calls']} |"
        )
    (out / f"research_workflow_vs_deepagents_{stamp}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if k != "pairs"}, ensure_ascii=False, indent=2))
    print("EVIDENCE", path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
