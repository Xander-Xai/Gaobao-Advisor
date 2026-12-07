"""G04.4 F-027A offline re-judge for evidence-anchored policy synonyms.

Reads the ORIGINAL stored model answers (no model calls) and re-scores them with
the existing deterministic oracle, once as-is (baseline) and once with the
``policy_synonym_overlay_g04_4.json`` overlay merged into the case in memory.

This does NOT modify the frozen holdout dataset and does NOT overwrite the
historical 23/30 result. It writes a separate receipt marked
``PENDING_OWNER_REVIEW`` so the canonical historical measurement stays intact.

Usage:
  PYTHONPATH=<worktree> .venv/bin/python -m \
      benchmarks.b_lite_20261206.rejudge_policy_synonyms_g04_4 \
      --responses-root <dir containing <run_id>/responses/*.json> \
      --out artifacts/g04_4_20261208
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from benchmarks.b_lite_20261206.eval_chat import ORACLE_VERSION, _score_case

HERE = Path(__file__).resolve().parent
DATASETS = HERE / "datasets"
HOLDOUT = DATASETS / "chat_holdout_20261208.json"
HARD = DATASETS / "chat_hard_cases_20261206.json"
OVERLAY = DATASETS / "policy_synonym_overlay_g04_4.json"
VARIANT = "must_include_synonyms@g04.4"

# run_id -> cases to re-judge from that run's stored responses
RUN_TARGETS = {
    "t03-holdout-initial-20261208": ["HOLD-POL-07"],
    "t03-holdout-regression-20261208": ["HOLD-POL-07"],
    "t02-gate-20261208": ["HARD-POL-07"],
}


def _load_cases() -> dict[str, dict]:
    cases: dict[str, dict] = {}
    for path in (HOLDOUT, HARD):
        for case in json.loads(path.read_text(encoding="utf-8")):
            cases[case["case_id"]] = case
    return cases


def _merge_overlay(case: dict, overlay: dict) -> dict:
    spec = overlay.get("cases", {}).get(case["case_id"])
    if not spec:
        return case
    merged = dict(case)
    merged["must_include_synonyms"] = spec.get("must_include_synonyms", {})
    merged["must_include_synonym_groups"] = spec.get("must_include_synonym_groups", {})
    return merged


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--responses-root", required=True)
    parser.add_argument("--out", required=True)
    args = parser.parse_args(argv)

    responses_root = Path(args.responses_root)
    out_dir = Path(args.out)
    cases = _load_cases()
    overlay = json.loads(OVERLAY.read_text(encoding="utf-8"))

    records = []
    for run_id, case_ids in RUN_TARGETS.items():
        for case_id in case_ids:
            response_path = responses_root / run_id / "responses" / f"{case_id}.json"
            if not response_path.exists():
                records.append(
                    {
                        "case_id": case_id,
                        "run_id": run_id,
                        "status": "MISSING_RESPONSE",
                        "response_path": str(response_path),
                    }
                )
                continue
            stored = json.loads(response_path.read_text(encoding="utf-8"))
            result = stored["result"]
            case = cases[case_id]
            baseline = _score_case(case, result, None)
            variant = _score_case(_merge_overlay(case, overlay), result, None)
            records.append(
                {
                    "case_id": case_id,
                    "run_id": run_id,
                    "response_path": str(response_path),
                    "route": result.get("route"),
                    "reply_has_canonical_term": all(
                        t in (result.get("reply") or "") for t in case.get("must_include_terms") or []
                    ),
                    "baseline": {
                        "task_success": baseline["task_success"],
                        "failure_codes": baseline["failure_codes"],
                        "dimensions": baseline["dimensions"],
                    },
                    "variant": {
                        "task_success": variant["task_success"],
                        "failure_codes": variant["failure_codes"],
                        "dimensions": variant["dimensions"],
                    },
                }
            )

    # Negative self-check: the overlay must not let a wrong conclusion pass.
    neg_case = _merge_overlay(cases["HOLD-POL-07"], overlay)
    neg = _score_case(
        neg_case,
        {"reply": "G1_core_method：平行志愿的顺序不重要，随便填即可。", "route": "POLICY_RAG", "http_status": 200},
        None,
    )
    negative_control = {
        "input": "wrong conclusion '顺序不重要'",
        "task_success": neg["task_success"],
        "failure_codes": neg["failure_codes"],
        "passes_wrong_conclusion": neg["task_success"],
    }

    receipt = {
        "schema": "g04.4-policy-synonym-rejudge/v1",
        "status": overlay.get("status", "PENDING_OWNER_REVIEW"),
        "status_history": overlay.get("status_history", ["PENDING_OWNER_REVIEW"]),
        "owner_review": overlay.get("owner_review"),
        "base_oracle_version": ORACLE_VERSION,
        "scorer_variant": VARIANT,
        "overlay_file": str(OVERLAY.relative_to(HERE.parents[1])),
        "overlay_evidence": overlay.get("evidence"),
        "original_answer_source": "stored private responses from G04.3 (git a3e261c, git_dirty=true); no new model calls",
        "change_rationale": (
            "The policy scorer required exact-term recitation of '一次投档'. HOLD-POL-07 answers express the same "
            "policy meaning using the cited evidence group's own wording ('一旦/一经投档即不再检索后续志愿'). "
            "The overlay accepts evidence-anchored equivalents while keeping must_include_terms as one accepted form and "
            "all must_exclude_terms/negation checks in force."
        ),
        "historical_reference": "Original G04.3 holdout 23/30 and regression 6/8 are NOT overwritten and remain the canonical measurement.",
        "records": records,
        "negative_control": negative_control,
    }

    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "policy_synonym_rejudge_g04_4.json").write_text(
        json.dumps(receipt, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(receipt, ensure_ascii=False, indent=2))
    return 0 if not negative_control["passes_wrong_conclusion"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
