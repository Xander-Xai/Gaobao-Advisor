"""Checks for the synthetic oracle evaluation harness, not production behavior."""

import json

import pytest

from benchmarks.harness_answer_eval import grade_structured_facts
from benchmarks.independent_oracle_probe import cases, evaluate


def test_cases_have_unique_ids_and_both_labels():
    suite = cases()
    assert len({case["id"] for case in suite}) == len(suite)
    assert sum(case["valid"] for case in suite) >= 10
    assert sum(not case["valid"] for case in suite) >= 20


def test_confusion_matrix_retains_exceptions_and_uses_all_cases():
    suite = [
        {"id": "a", "valid": False, "answer": "", "expected": [], "observations": []},
        {"id": "b", "valid": False, "answer": "", "expected": [], "observations": []},
        {"id": "c", "valid": True, "answer": "", "expected": [], "observations": []},
        {"id": "d", "valid": True, "answer": "", "expected": [], "observations": []},
        {"id": "e", "valid": True, "answer": "", "expected": [], "observations": []},
    ]
    results = iter([False, True, False, True, RuntimeError("failure")])

    def scorer(*args):
        value = next(results)
        if isinstance(value, Exception):
            raise value
        return {"status": "SCORED", "passed": value, "failure_codes": []}

    report = evaluate(suite, scorer)
    assert report["counts"] == {
        "tp": 1,
        "fn": 1,
        "fp": 1,
        "tn": 1,
        "errors": 1,
        "invalid_total": 2,
        "valid_total": 3,
        "total": 5,
    }
    assert report["cases"][-1]["exception_type"] == "RuntimeError"


@pytest.mark.parametrize("source_ids", ["prefix-s1-suffix", None, 42, ["s1", None]])
def test_malformed_source_lists_do_not_authorize_citations(source_ids):
    fact = {"tool": "lookup", "school": "synthetic", "score": "541"}
    answer = json.dumps({"synthetic_demo": True, "facts": [{**fact, "source_id": "s1"}]})
    observation = {"tool": "lookup", "result": {"school": "synthetic", "score": "541", "source_ids": source_ids}}
    result = grade_structured_facts(answer, [fact], [observation])
    assert result["passed"] is False
    assert "citation_not_bound_to_fact" in result["failure_codes"]


@pytest.mark.parametrize(
    ("expected_value", "claimed_value", "observed_value"),
    [
        (1, True, 1),
        (1, 1, True),
        ({"rank": 1}, {"rank": True}, {"rank": 1}),
    ],
)
def test_fact_values_require_matching_types(expected_value, claimed_value, observed_value):
    expected = [{"tool": "lookup", "school": "synthetic", "score": expected_value}]
    answer = json.dumps(
        {
            "synthetic_demo": True,
            "facts": [{"tool": "lookup", "school": "synthetic", "score": claimed_value, "source_id": "s1"}],
        }
    )
    observations = [
        {"tool": "lookup", "result": {"school": "synthetic", "score": observed_value, "source_ids": ["s1"]}}
    ]
    assert grade_structured_facts(answer, expected, observations)["passed"] is False


def test_correct_numeric_facts_and_valid_source_lists_still_pass():
    fact = {"tool": "lookup", "school": "synthetic", "score": 1}
    answer = json.dumps({"synthetic_demo": True, "facts": [{**fact, "source_id": "s1"}]})
    observations = [{"tool": "lookup", "result": {"school": "synthetic", "score": 1, "source_ids": ["s1"]}}]
    assert grade_structured_facts(answer, [fact], observations)["passed"] is True
