"""Fail CI when the fixed synthetic business-eval contract regresses."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

DEFAULT_BASELINE = Path(__file__).parent / "fixtures" / "business_eval_baseline.json"


def verify_report(report: dict[str, Any], baseline: dict[str, Any]) -> list[str]:
    """Compare only stable contract metrics; ignore run IDs and wall-clock time."""
    failures: list[str] = []
    for key in ("schema_version", "evaluation_contract", "dataset_profile", "controller", "dataset_sha256"):
        expected = baseline.get(key)
        actual = report.get(key)
        if actual != expected:
            failures.append(f"{key}: expected {expected!r}, got {actual!r}")
    for key, expected in (baseline.get("required") or {}).items():
        actual = report.get(key)
        if actual != expected:
            failures.append(f"{key}: expected {expected!r}, got {actual!r}")
    for key, maximum in (baseline.get("maximum") or {}).items():
        actual = report.get(key)
        if type(actual) is not int or actual > maximum:
            failures.append(f"{key}: expected integer <= {maximum}, got {actual!r}")
    results = report.get("results")
    if not isinstance(results, list) or len(results) != baseline.get("required", {}).get("cases"):
        failures.append("results: expected one result per frozen business case")
    else:
        for item in results:
            if not isinstance(item, dict) or item.get("passed") is not True or item.get("failure_codes") != []:
                failures.append(
                    f"case {item.get('case_id') if isinstance(item, dict) else '<invalid>'}: failed or has failure codes"
                )
                continue
            if not isinstance(item.get("trace_receipt"), dict):
                failures.append(f"case {item.get('case_id')}: trace receipt is missing")
    return failures


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", required=True, type=Path)
    parser.add_argument("--baseline", type=Path, default=DEFAULT_BASELINE)
    args = parser.parse_args(argv)
    try:
        report = json.loads(args.report.read_text(encoding="utf-8"))
        baseline = json.loads(args.baseline.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        parser.error(f"could not read evaluation report/baseline: {exc}")
    if not isinstance(report, dict) or not isinstance(baseline, dict):
        parser.error("evaluation report and baseline must be JSON objects")
    failures = verify_report(report, baseline)
    if failures:
        print("Synthetic business-eval regression gate FAILED:")
        for failure in failures:
            print(f"- {failure}")
        return 1
    print("Synthetic business-eval regression gate PASSED (fictional deterministic fixture only)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
