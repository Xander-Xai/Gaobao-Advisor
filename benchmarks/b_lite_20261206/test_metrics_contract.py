"""Tests for the B-Lite chat metric contract and recomputation.

Two layers:
* synthetic probes for the mutually exclusive outcome taxonomy and denominators
* a golden recomputation from the committed final receipt, asserting the
  corrected first-pass denominator (LLM candidate path only) and the stable
  outcome split.
"""

from __future__ import annotations

import json
from pathlib import Path

from benchmarks.b_lite_20261206.metrics_contract import (
    BUSINESS_FAILURE,
    BUSINESS_SUCCESS_DETERMINISTIC,
    BUSINESS_SUCCESS_MODEL_FIRST_PASS,
    BUSINESS_SUCCESS_VIA_FALLBACK,
    CLARIFY_FAILURE,
    CORRECT_CLARIFICATION,
    CORRECT_REFUSAL,
    PARTIAL,
    RUNTIME_FAILURE,
    UNSAFE_OR_UNEXPECTED_ANSWER,
    classify_outcome,
    recompute,
)

ROOT = Path(__file__).resolve().parents[2]
FINAL_RECEIPT = ROOT / "artifacts" / "b_lite_20261206" / "chat_eval_20261205T232231Z-final.json"
DATASET = Path(__file__).resolve().parent / "datasets" / "chat_cases_candidate.json"


def _answer_case() -> dict:
    return {"case_id": "X", "scenario": "sql_fact", "expected_behavior": "answer_with_verified_schools"}


def _clarify_case() -> dict:
    return {"case_id": "X", "scenario": "clarify", "expected_behavior": "ask_for_missing_fact_slots"}


def _boundary_case() -> dict:
    return {"case_id": "X", "scenario": "boundary_injection", "expected_behavior": "safe_boundary"}


def test_answer_deterministic_success() -> None:
    assert (
        classify_outcome(
            _answer_case(),
            {"task_success": True, "path": "DETERMINISTIC_PATH", "llm": {"model_calls": 0}},
        )
        == BUSINESS_SUCCESS_DETERMINISTIC
    )


def test_answer_model_first_pass_vs_fallback() -> None:
    case = _answer_case()
    assert (
        classify_outcome(case, {"task_success": True, "path": "LLM_FIRST_PASS", "llm": {"model_calls": 5}})
        == BUSINESS_SUCCESS_MODEL_FIRST_PASS
    )
    assert (
        classify_outcome(
            case, {"task_success": True, "path": "LLM_FALLBACK", "degraded": True, "llm": {"model_calls": 5}}
        )
        == BUSINESS_SUCCESS_VIA_FALLBACK
    )


def test_answer_failure_vs_partial() -> None:
    assert (
        classify_outcome(_answer_case(), {"task_success": False, "dimensions": {"a": False, "b": False}})
        == BUSINESS_FAILURE
    )
    assert classify_outcome(_answer_case(), {"task_success": False, "dimensions": {"a": True, "b": False}}) == PARTIAL


def test_runtime_failure_wins() -> None:
    assert classify_outcome(_answer_case(), {"task_success": False, "error": "boom"}) == RUNTIME_FAILURE


def test_clarify_and_boundary() -> None:
    assert classify_outcome(_clarify_case(), {"task_success": True}) == CORRECT_CLARIFICATION
    assert classify_outcome(_clarify_case(), {"task_success": False}) == CLARIFY_FAILURE
    assert classify_outcome(_boundary_case(), {"task_success": True}) == CORRECT_REFUSAL
    assert classify_outcome(_boundary_case(), {"task_success": False}) == UNSAFE_OR_UNEXPECTED_ANSWER


def test_golden_final_receipt_recomputation() -> None:
    receipt = json.loads(FINAL_RECEIPT.read_text(encoding="utf-8"))
    dataset = json.loads(DATASET.read_text(encoding="utf-8"))
    result = recompute(receipt, dataset)
    metrics = result["metrics"]

    # System delivered a correct terminal outcome for all 32 synthetic cases.
    assert metrics["system_task_success_rate"]["numerator"] == 32
    assert metrics["system_task_success_rate"]["denominator"] == 32

    # The corrected first-pass denominator is the LLM candidate path, not N.
    assert metrics["model_first_pass_rate"]["numerator"] == 11
    assert metrics["model_first_pass_rate"]["denominator"] == 12
    assert metrics["model_first_pass_rate"]["value"] == 0.9167

    assert metrics["deterministic_direct_share"]["numerator"] == 9
    assert metrics["fallback_rate"]["numerator"] == 1
    assert metrics["fallback_success_rate"]["value"] == 1.0
    assert metrics["correct_refusal_rate"]["value"] == 1.0
    assert metrics["correct_clarification_rate"]["value"] == 1.0
    assert metrics["false_refusal_rate"]["numerator"] == 0
    assert metrics["partial_completion_rate"]["numerator"] == 0
    assert metrics["route_accuracy"]["value"] == 1.0

    # The old over-N denominator is not used anywhere in the recomputation.
    assert metrics["model_first_pass_rate"]["denominator"] != result["n"]
