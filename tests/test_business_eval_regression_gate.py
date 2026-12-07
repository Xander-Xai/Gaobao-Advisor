"""The frozen synthetic business baseline must fail closed on drift."""

from __future__ import annotations

import json
from pathlib import Path

from benchmarks.verify_business_eval_baseline import DEFAULT_BASELINE, verify_report


def _baseline():
    return json.loads(DEFAULT_BASELINE.read_text(encoding="utf-8"))


def _report():
    baseline = _baseline()
    required = baseline["required"]
    return {
        "schema_version": baseline["schema_version"],
        "evaluation_contract": baseline["evaluation_contract"],
        "dataset_profile": baseline["dataset_profile"],
        "controller": baseline["controller"],
        "dataset_sha256": baseline["dataset_sha256"],
        **required,
        "total_tool_calls": baseline["maximum"]["total_tool_calls"],
        "total_model_steps": baseline["maximum"]["total_model_steps"],
        "results": [
            {"case_id": f"case-{index}", "passed": True, "failure_codes": [], "trace_receipt": {}}
            for index in range(required["cases"])
        ],
        "run_id": "ignored-nondeterministic-run-id",
        "elapsed_ms": 12345.67,
    }


def test_frozen_baseline_accepts_exact_contract_and_ignores_run_metadata():
    assert verify_report(_report(), _baseline()) == []


def test_failure_to_pass_all_cases_blocks_regression_gate():
    report = _report()
    report["passed"] -= 1
    report["results"][0]["passed"] = False
    report["results"][0]["failure_codes"] = ["citation_not_bound"]
    failures = verify_report(report, _baseline())
    assert any(failure.startswith("passed:") for failure in failures)
    assert any("case-0" in failure for failure in failures)


def test_changed_dataset_digest_requires_explicit_baseline_review():
    report = _report()
    report["dataset_sha256"] = "0" * 64
    assert any(failure.startswith("dataset_sha256:") for failure in verify_report(report, _baseline()))


def test_tool_and_step_inflation_is_blocked():
    report = _report()
    report["total_tool_calls"] += 1
    assert any(failure.startswith("total_tool_calls:") for failure in verify_report(report, _baseline()))


def test_frozen_dataset_matches_current_case_definitions():
    from benchmarks.decision_card_business_eval import _digest, frozen_cases

    baseline = _baseline()
    assert _digest(frozen_cases()) == baseline["dataset_sha256"]


def test_default_baseline_is_checked_into_benchmarks_fixtures():
    assert DEFAULT_BASELINE == Path(__file__).parents[1] / "benchmarks" / "fixtures" / "business_eval_baseline.json"
