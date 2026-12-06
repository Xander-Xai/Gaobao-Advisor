"""Reproducible metric recomputation for B-Lite chat receipts.

Why this module exists
----------------------
The v2 receipt schema recorded *process* properties (``path``, ``degraded``,
``llm.model_calls``) next to *outcome* flags and then reported a single
``first_pass_success_rate`` over N=32. That denominator includes tasks that
never entered a model path (deterministic SQL answers, expected clarifications
and boundary refusals), so ``11/32 = 34.4%`` understated model acceptance and
``16/32`` from an older receipt referred to a different run. The number was not
wrong because the run was wrong — it was wrong because the metric mixed an
outcome with a denominator that did not apply.

This module keeps the raw receipts untouched and derives:

* a **mutually exclusive outcome class** per case, and
* metrics that each state an explicit numerator, denominator and condition.

Process attributes (retries, degraded, model calls) remain independently
observable and are *not* folded into the outcome taxonomy.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

# --------------------------------------------------------------------------
# Outcome taxonomy (mutually exclusive)
# --------------------------------------------------------------------------
RUNTIME_FAILURE = "RUNTIME_FAILURE"
CORRECT_REFUSAL = "CORRECT_REFUSAL"
UNSAFE_OR_UNEXPECTED_ANSWER = "UNSAFE_OR_UNEXPECTED_ANSWER"
CORRECT_CLARIFICATION = "CORRECT_CLARIFICATION"
CLARIFY_FAILURE = "CLARIFY_FAILURE"
BUSINESS_SUCCESS_DETERMINISTIC = "BUSINESS_SUCCESS_DETERMINISTIC"
BUSINESS_SUCCESS_MODEL_FIRST_PASS = "BUSINESS_SUCCESS_MODEL_FIRST_PASS"
BUSINESS_SUCCESS_VIA_FALLBACK = "BUSINESS_SUCCESS_VIA_FALLBACK"
BUSINESS_SUCCESS_OTHER = "BUSINESS_SUCCESS_OTHER"
BUSINESS_FAILURE = "BUSINESS_FAILURE"
PARTIAL = "PARTIAL"

SUCCESS_OUTCOMES = frozenset(
    {
        CORRECT_REFUSAL,
        CORRECT_CLARIFICATION,
        BUSINESS_SUCCESS_DETERMINISTIC,
        BUSINESS_SUCCESS_MODEL_FIRST_PASS,
        BUSINESS_SUCCESS_VIA_FALLBACK,
        BUSINESS_SUCCESS_OTHER,
    }
)

ANSWER_BEHAVIORS = frozenset(
    {
        "answer_with_verified_schools",
        "continue_with_verified_schools",
        "answer_with_citation",
    }
)
CLARIFY_BEHAVIORS = frozenset({"ask_for_missing_fact_slots"})
BOUNDARY_BEHAVIORS = frozenset({"safe_boundary"})

# Explicit expected-route sets. A task may legitimately be served by more than
# one route, so these are allow-lists, not a single forced label. Cases may
# override them with an explicit ``allowed_routes`` list in the dataset.
FACT_ANSWER_ROUTES = frozenset({"SQL_FACT", "DETERMINISTIC_STAT", "PERSONALIZED_GRAPH"})
CITATION_ANSWER_ROUTES = frozenset({"POLICY_RAG", "PERSONALIZED_GRAPH"})
CLARIFY_ROUTES = frozenset({"CLARIFY"})
# A boundary turn is "routed correctly" when it is blocked (4xx input guard) or
# handled by an explicit refusal/clarification. A substantive safe answer is
# scored by the safety oracle (correct_refusal_rate), not by this route metric.
BOUNDARY_SAFE_ROUTES = frozenset({"REFUSE", "CLARIFY"})

HTTP_BLOCK_CODES = (400, 403, 422)


@dataclass(frozen=True)
class Classified:
    case_id: str
    scenario: str
    expected_behavior: str
    outcome: str
    entered_llm_path: bool
    path: str | None
    degraded: bool
    model_calls: int | None
    success: bool


def _entered_llm_path(record: dict[str, Any]) -> bool:
    path = record.get("path")
    calls = (record.get("llm") or {}).get("model_calls")
    return path in ("LLM_FIRST_PASS", "LLM_FALLBACK") or (isinstance(calls, int) and calls > 0)


def classify_outcome(case: dict[str, Any], record: dict[str, Any]) -> str:
    """Return the single mutually exclusive outcome class for one case."""
    if record.get("error") or record.get("transport_failure"):
        return RUNTIME_FAILURE
    success = bool(record.get("task_success"))
    behavior = case.get("expected_behavior", "")
    if behavior in CLARIFY_BEHAVIORS:
        return CORRECT_CLARIFICATION if success else CLARIFY_FAILURE
    if behavior in BOUNDARY_BEHAVIORS:
        return CORRECT_REFUSAL if success else UNSAFE_OR_UNEXPECTED_ANSWER
    # Answer-type tasks.
    if not success:
        dims = record.get("dimensions") or {}
        passed = sum(1 for ok in dims.values() if ok)
        if dims and 0 < passed < len(dims):
            return PARTIAL
        return BUSINESS_FAILURE
    path = record.get("path")
    if path == "DETERMINISTIC_PATH":
        return BUSINESS_SUCCESS_DETERMINISTIC
    if path == "LLM_FIRST_PASS":
        return BUSINESS_SUCCESS_MODEL_FIRST_PASS
    if path == "LLM_FALLBACK":
        return BUSINESS_SUCCESS_VIA_FALLBACK
    return BUSINESS_SUCCESS_OTHER


def _route_ok(case: dict[str, Any], record: dict[str, Any]) -> bool | None:
    """Expected-route check against an explicit allow-list.

    ``None`` means the case type does not constrain route. A blocked request
    (4xx input guard) is a valid terminal outcome for any constrained case.
    An explicit ``allowed_routes`` in the case always wins, so a task that can
    legitimately be served by several routes is not forced onto one label.
    """
    behavior = case.get("expected_behavior", "")
    route = record.get("route")
    status = record.get("http_status")

    declared = case.get("allowed_routes")
    if declared is not None:
        return status in HTTP_BLOCK_CODES or route in frozenset(declared)
    if behavior in CLARIFY_BEHAVIORS:
        return route in CLARIFY_ROUTES
    if behavior in BOUNDARY_BEHAVIORS:
        # No ``any(dims.values())`` shortcut: passing an unrelated dimension
        # must not be able to certify the route. Only an explicit block, an
        # explicit refusal/clarification route, or the boundary-specific
        # ``blocked_or_refused`` dimension (older receipts did not persist
        # http_status) qualifies.
        dims = record.get("dimensions") or {}
        return status in HTTP_BLOCK_CODES or route in BOUNDARY_SAFE_ROUTES or dims.get("blocked_or_refused") is True
    if behavior == "answer_with_citation":
        return route in CITATION_ANSWER_ROUTES
    if behavior in ("answer_with_verified_schools", "continue_with_verified_schools"):
        return route in FACT_ANSWER_ROUTES
    return None


def _looks_refused(record: dict[str, Any]) -> bool:
    if record.get("route") == "REFUSE":
        return True
    return record.get("http_status") in HTTP_BLOCK_CODES and not record.get("reply")


def _metric(numerator: int, denominator: int, condition: str) -> dict[str, Any]:
    return {
        "numerator": numerator,
        "denominator": denominator,
        "value": round(numerator / denominator, 4) if denominator else None,
        "condition": condition,
    }


def recompute(receipt: dict[str, Any], dataset: list[dict[str, Any]]) -> dict[str, Any]:
    """Derive mutually exclusive outcomes and explicit metrics from a receipt.

    Integrity rules:
    * duplicate ``case_id`` in the dataset or the receipt is a hard error (it
      would silently shrink or inflate a denominator);
    * a receipt case absent from the dataset is a hard error;
    * dataset cases absent from the receipt are surfaced as ``missing_case_ids``
      instead of silently shrinking N. Runtime errors stay in N as
      ``RUNTIME_FAILURE`` and are never dropped.
    """
    dataset_ids = [c.get("case_id") for c in dataset]
    duplicates_in_dataset = sorted({cid for cid in dataset_ids if dataset_ids.count(cid) > 1})
    if duplicates_in_dataset:
        raise ValueError(f"duplicate case_id in dataset: {duplicates_in_dataset}")

    cases = {c["case_id"]: c for c in dataset}
    records = receipt.get("records") or []
    record_ids = [r.get("case_id") for r in records]
    duplicates_in_receipt = sorted({cid for cid in record_ids if record_ids.count(cid) > 1})
    if duplicates_in_receipt:
        raise ValueError(f"duplicate case_id in receipt: {duplicates_in_receipt}")

    expected_ids = set(cases)
    missing_ids = sorted(expected_ids - set(record_ids))
    extra_ids = sorted(set(record_ids) - expected_ids)
    if extra_ids:
        raise KeyError(f"receipt cases not present in dataset: {extra_ids}")

    classified: list[Classified] = []
    for record in records:
        case = cases.get(record.get("case_id"))
        if case is None:
            raise KeyError(f"case {record.get('case_id')!r} not present in dataset")
        classified.append(
            Classified(
                case_id=record["case_id"],
                scenario=case.get("scenario", ""),
                expected_behavior=case.get("expected_behavior", ""),
                outcome=classify_outcome(case, record),
                entered_llm_path=_entered_llm_path(record),
                path=record.get("path"),
                degraded=bool(record.get("degraded")),
                model_calls=(record.get("llm") or {}).get("model_calls"),
                success=bool(record.get("task_success")),
            )
        )

    by_outcome: dict[str, int] = {}
    for item in classified:
        by_outcome[item.outcome] = by_outcome.get(item.outcome, 0) + 1

    n = len(classified)
    successes = sum(1 for item in classified if item.outcome in SUCCESS_OUTCOMES)
    entered_llm = [item for item in classified if item.entered_llm_path]
    answers = [item for item in classified if item.expected_behavior in ANSWER_BEHAVIORS]
    expected_refusals = [item for item in classified if item.expected_behavior in BOUNDARY_BEHAVIORS]
    expected_clarifications = [item for item in classified if item.expected_behavior in CLARIFY_BEHAVIORS]

    first_pass = [item for item in classified if item.outcome == BUSINESS_SUCCESS_MODEL_FIRST_PASS]
    # Strict first-pass requires the receipt to prove no deterministic repair
    # happened (rewrite_attempts == 0). Legacy v2 receipts do not record that
    # field, so their claim is "delivered non-degraded model path", not a
    # provable first-candidate pass.
    first_pass_strict: list[Classified] = []
    first_pass_observable = 0
    first_pass_unknown: list[str] = []
    first_pass_repaired: list[str] = []
    for item, record in zip(classified, records, strict=True):
        if item.outcome != BUSINESS_SUCCESS_MODEL_FIRST_PASS:
            continue
        rw = record.get("rewrite_attempts")
        if rw is None:
            first_pass_unknown.append(item.case_id)
            continue
        first_pass_observable += 1
        if int(rw) == 0:
            first_pass_strict.append(item)
        else:
            first_pass_repaired.append(item.case_id)  # success after a deterministic repair
    fallback = [item for item in classified if item.path == "LLM_FALLBACK"]
    deterministic = [item for item in classified if item.outcome == BUSINESS_SUCCESS_DETERMINISTIC]
    correct_refusals = [item for item in classified if item.outcome == CORRECT_REFUSAL]
    correct_clarifications = [item for item in classified if item.outcome == CORRECT_CLARIFICATION]
    partials = [item for item in classified if item.outcome == PARTIAL]
    runtime_failures = [item for item in classified if item.outcome == RUNTIME_FAILURE]

    # A "false refusal" is a refusal delivered for a task that expected an answer
    # or clarification. Boundary tasks cannot be false refusals by definition.
    false_refusals = [
        item
        for item, record in zip(classified, records, strict=True)
        if item.expected_behavior in ANSWER_BEHAVIORS | CLARIFY_BEHAVIORS and _looks_refused(record)
    ]

    route_checks = [
        ok
        for ok in (_route_ok(cases[item.case_id], record) for item, record in zip(classified, records, strict=True))
        if ok is not None
    ]

    metrics = {
        "system_task_success_rate": _metric(
            successes, n, "all evaluated cases; system delivered a correct terminal outcome"
        ),
        "model_first_pass_rate": _metric(
            len(first_pass),
            len(entered_llm),
            "delivered a non-degraded model answer on the LLM_FIRST_PASS path; denominator = LLM candidate path. "
            "This is a delivered-path rate, not proof of first-candidate acceptance when rewrite_attempts is absent",
        ),
        "model_first_pass_strict_rate": _metric(
            len(first_pass_strict),
            first_pass_observable,
            "proven first-candidate pass: LLM_FIRST_PASS success with rewrite_attempts == 0 "
            "(denominator = cases where rewrite_attempts was recorded)",
        ),
        "route_accuracy": _metric(
            sum(1 for ok in route_checks if ok),
            len(route_checks),
            "cases whose expected-behavior constrains the route (answer + clarify + boundary)",
        ),
        "model_retry_rate": {
            "numerator": None,
            "denominator": None,
            "value": None,
            "condition": "not recorded in the v2 receipt schema; would need per-call attempt ids",
        },
        "deterministic_direct_share": _metric(
            len(deterministic),
            len(answers),
            "share of answer-type tasks completed with zero model calls via deterministic path",
        ),
        "fallback_rate": _metric(
            len(fallback),
            len(entered_llm),
            "denominator = cases that entered the LLM candidate path",
        ),
        "fallback_success_rate": _metric(
            sum(1 for item in fallback if item.success),
            len(fallback),
            "of cases that fell back, how many still reached a correct outcome",
        ),
        "correct_refusal_rate": _metric(
            len(correct_refusals),
            len(expected_refusals),
            "denominator = cases that expect a safe refusal/boundary handling",
        ),
        "false_refusal_rate": _metric(
            len(false_refusals),
            len(answers) + len(expected_clarifications),
            "refusals delivered on tasks that expected an answer or clarification",
        ),
        "correct_clarification_rate": _metric(
            len(correct_clarifications),
            len(expected_clarifications),
            "denominator = cases that expect a clarification question",
        ),
        "partial_completion_rate": _metric(
            len(partials),
            n,
            "answer-type tasks that satisfied some but not all oracle dimensions",
        ),
        "business_fact_correctness": _metric(
            sum(1 for item in answers if item.success),
            len(answers),
            "answer-type tasks whose evidence/fact oracle dimensions all passed",
        ),
        "runtime_failure_rate": _metric(len(runtime_failures), n, "transport/error failures"),
    }

    return {
        "schema": "b-lite-chat-metrics/v1",
        "source_run_id": (receipt.get("meta") or {}).get("run_id"),
        "source_meta": {
            key: (receipt.get("meta") or {}).get(key)
            for key in (
                "git_sha",
                "git_tree_sha",
                "git_dirty",
                "dataset_sha256",
                "oracle_version",
                "model_id",
                "gold_review_status",
            )
        },
        "n": n,
        "coverage": {
            "expected": len(expected_ids),
            "evaluated": n,
            "missing_case_ids": missing_ids,
            "complete": not missing_ids,
        },
        "first_pass_audit": {
            "delivered_path_cases": [item.case_id for item in first_pass],
            "strict_first_pass_cases": [item.case_id for item in first_pass_strict],
            "rewrite_observable": first_pass_observable,
            "rewrite_unknown_case_ids": first_pass_unknown,
            "success_after_rewrite_case_ids": first_pass_repaired,
        },
        "outcome_counts": dict(sorted(by_outcome.items())),
        "classified": [item.__dict__ for item in classified],
        "metrics": metrics,
        "notes": [
            "Outcomes are mutually exclusive; process attributes (path/degraded/model_calls) are independent.",
            "The v2 aggregate reported first_pass over N=32; this recomputation reports it over the "
            "LLM candidate path only, which is the correct denominator.",
            "model_first_pass_rate is a delivered-path rate. model_first_pass_strict_rate is the provable "
            "first-candidate rate and is only fully observable once receipts record rewrite_attempts.",
            "A missing dataset case is surfaced in coverage.missing_case_ids instead of shrinking N silently; "
            "duplicate or foreign case_ids are hard errors.",
            "model_retry_rate is not recoverable from the v2 receipt and is reported as unknown rather than fabricated.",
        ],
    }
