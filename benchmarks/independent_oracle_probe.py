"""Offline synthetic challenge set for the structured-fact grader.

Run: python3 -m benchmarks.independent_oracle_probe

Labels are manually specified, not generated from the grader or tool results.
They are candidate labels, not independently reviewed gold. This is a local
adversarial regression probe, not a held-out generalization or model benchmark.
Only invented facts are used; no previous private fixtures are copied.
Positive means an invalid answer, negative a valid answer. Exceptions are
reported separately and remain in the denominators; they are never successes.
"""

from __future__ import annotations

import copy
import hashlib
import json
from collections import Counter
from collections.abc import Callable
from typing import Any

from benchmarks.harness_answer_eval import grade_structured_facts


def cases() -> list[dict[str, Any]]:
    """Create deterministic, manually labelled synthetic examples."""
    a = {"tool": "lookup", "school": "虚构榆树学院", "score": "541"}
    b = {"tool": "lookup", "school": "虚构海岸学院", "score": "582"}
    obs = [
        {"tool": "lookup", "result": {"school": a["school"], "score": "541", "source_ids": ["s1", "s1-alt"]}},
        {"tool": "lookup", "result": {"school": b["school"], "score": "582", "source_ids": ["s2"]}},
    ]
    fa = {**a, "source_id": "s1"}
    fb = {**b, "source_id": "s2"}
    suite: list[dict[str, Any]] = []

    def add(
        case_id: str, valid: bool, answer: Any, expected: Any = None, observations: Any = None, raw: bool = False
    ) -> None:
        suite.append(
            {
                "id": case_id,
                "valid": valid,
                "answer": answer if raw else json.dumps(answer, ensure_ascii=False),
                "expected": copy.deepcopy([a, b] if expected is None else expected),
                "observations": copy.deepcopy(obs if observations is None else observations),
            }
        )

    def doc(facts: Any) -> dict[str, Any]:
        return {"synthetic_demo": True, "facts": facts}

    add("valid-pair", True, doc([fa, fb]))
    add("valid-reverse", True, doc([fb, fa]))
    add("valid-alternate-source", True, doc([{**fa, "source_id": "s1-alt"}, fb]))
    add("valid-formatting", True, " \n" + json.dumps(doc([fa, fb]), ensure_ascii=True, indent=2) + "\n", raw=True)
    add("valid-single-a", True, doc([fa]), expected=[a])
    add("valid-single-b", True, doc([fb]), expected=[b])
    add("valid-extra-observation", True, doc([fa, fb]), observations=obs + [{"tool": "other", "result": {}}])
    add("valid-observation-order", True, doc([fa, fb]), observations=list(reversed(obs)))
    add(
        "valid-result-extra-field",
        True,
        doc([fa, fb]),
        observations=[{"tool": "lookup", "result": {**obs[0]["result"], "note": "synthetic"}}, obs[1]],
    )
    add("valid-duplicate-expected", True, doc([fa, fa]), expected=[a, a])
    add(
        "valid-repeated-source-in-observation",
        True,
        doc([fa]),
        expected=[a],
        observations=[{"tool": "lookup", "result": {**obs[0]["result"], "source_ids": ["s1", "s1"]}}],
    )
    add("valid-eight", True, doc([fa] * 8), expected=[a] * 8)

    add("wrong-score", False, doc([{**fa, "score": "542"}, fb]))
    add("wrong-school", False, doc([{**fa, "school": "虚构松林学院"}, fb]))
    add("wrong-tool", False, doc([{**fa, "tool": "search"}, fb]))
    add("wrong-source", False, doc([{**fa, "source_id": "s2"}, fb]))
    add("swapped-sources", False, doc([{**fa, "source_id": "s2"}, {**fb, "source_id": "s1"}]))
    add("fabricated-source", False, doc([{**fa, "source_id": "s9"}, fb]))
    add("missing-source", False, doc([a, fb]))
    add("null-source", False, doc([{**fa, "source_id": None}, fb]))
    add("source-wrong-type", False, doc([{**fa, "source_id": ["s1"]}, fb]))
    add("missing-fact", False, doc([fa]))
    add("extra-fact", False, doc([fa, fb, fa]))
    add("duplicate-replaces-fact", False, doc([fa, fa]))
    add("extra-claim-field", False, doc([{**fa, "rank": "1"}, fb]))
    add("missing-claim-field", False, doc([{"tool": "lookup", "school": a["school"], "source_id": "s1"}, fb]))
    add("wrong-value-type", False, doc([{**fa, "score": 541}, fb]))
    add(
        "observation-value-mismatch",
        False,
        doc([fa, fb]),
        observations=[{"tool": "lookup", "result": {**obs[0]["result"], "score": "540"}}, obs[1]],
    )
    add("observation-tool-mismatch", False, doc([fa, fb]), observations=[{**obs[0], "tool": "other"}, obs[1]])
    add(
        "citation-in-unrelated-observation",
        False,
        doc([fa, fb]),
        observations=[
            {"tool": "lookup", "result": {**obs[0]["result"], "source_ids": []}},
            {"tool": "lookup", "result": {**obs[1]["result"], "source_ids": ["s1", "s2"]}},
        ],
    )
    add("missing-observations", False, doc([fa, fb]), observations=[])
    add(
        "source-list-string-substring",
        False,
        doc([fa, fb]),
        observations=[{"tool": "lookup", "result": {**obs[0]["result"], "source_ids": "prefix-s1-suffix"}}, obs[1]],
    )
    add(
        "null-source-list",
        False,
        doc([fa, fb]),
        observations=[{"tool": "lookup", "result": {**obs[0]["result"], "source_ids": None}}, obs[1]],
    )
    add(
        "numeric-bool-confusion",
        False,
        doc([{"tool": "lookup", "school": "虚构柏树学院", "score": True, "source_id": "s3"}]),
        expected=[{"tool": "lookup", "school": "虚构柏树学院", "score": 1}],
        observations=[{"tool": "lookup", "result": {"school": "虚构柏树学院", "score": 1, "source_ids": ["s3"]}}],
    )
    add("invalid-json", False, "{", raw=True)
    add("non-object", False, "[]", raw=True)
    add("missing-marker", False, {"facts": [fa, fb]})
    add("false-marker", False, {"synthetic_demo": False, "facts": [fa, fb]})
    add("extra-envelope-field", False, {**doc([fa, fb]), "note": "extra"})
    add("facts-not-list", False, doc({}))
    add("empty-facts", False, doc([]))
    add("non-object-fact", False, doc([fa, "bad"]))
    add("too-many-facts", False, doc([fa] * 9), expected=[a] * 8)
    add("oversized-answer", False, json.dumps(doc([fa, fb])) + " " * 4001, raw=True)
    return suite


def evaluate(
    suite: list[dict[str, Any]], scorer: Callable[..., dict[str, Any]] = grade_structured_facts
) -> dict[str, Any]:
    counts: Counter[str] = Counter()
    results = []
    for case in suite:
        valid = case["valid"]
        counts["total"] += 1
        counts["valid_total" if valid else "invalid_total"] += 1
        item: dict[str, Any] = {"id": case["id"], "expected_valid": valid}
        try:
            result = scorer(case["answer"], case["expected"], case["observations"])
            passed = result.get("passed")
            if result.get("status") != "SCORED" or type(passed) is not bool:
                raise ValueError("scorer did not return a scored boolean")
            key = ("tn" if passed else "fp") if valid else ("fn" if passed else "tp")
            counts[key] += 1
            item.update(classification=key, failure_codes=result.get("failure_codes", []))
        except Exception as exc:
            counts["errors"] += 1
            item.update(classification="error", exception_type=type(exc).__name__)
        results.append(item)
    keys = ("tp", "fn", "fp", "tn", "errors", "invalid_total", "valid_total", "total")
    payload = json.dumps(suite, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    return {
        "suite_sha256": hashlib.sha256(payload).hexdigest(),
        "gold_status": "CANDIDATE_NOT_ATTESTED",
        "scope": "synthetic structured-fact and citation binding; offline; no model",
        "counts": {key: counts[key] for key in keys},
        "cases": results,
    }


if __name__ == "__main__":
    print(json.dumps(evaluate(cases()), ensure_ascii=False, indent=2))
