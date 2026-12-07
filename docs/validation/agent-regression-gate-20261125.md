# Synthetic Agent Regression Gate — 2026-11-25

## Change

CI now compares `decision_card_business_eval` against the committed contract in
`benchmarks/fixtures/business_eval_baseline.json` using
`benchmarks.verify_business_eval_baseline`.

The gate fails when the frozen dataset digest changes, required cases or
holdouts fail, trace receipts disappear, safe abstentions regress, or aggregate
tool/model-step counts exceed the reviewed ceiling. Per-run IDs and elapsed
wall-clock time are intentionally excluded from the comparison.

## Evidence

- Fixture: 8 deterministic business cases; 4 holdout cases; expected dataset
  SHA-256 `fe2b7e03d2ded826eec6f6466feeaab204f1b22cd67d413149ad918c11122f0d`.
- Local run on the checked-out source: `8/8` cases passed, `8/8` traces
  validated, `4/4` holdouts passed, `40` tool calls, `48` model steps.
- Controller: `DETERMINISTIC_OBSERVATION_POLICY_NOT_LLM`.
- Dataset: fictional `SYNTHETIC_DEMO`; `real_admissions_accuracy` remains
  `NOT_MEASURED`; `human_review_complete` is false.

This is a repeatable regression guard for the synthetic deterministic contract.
It does not measure real model quality, real admissions correctness, provider
cost, production success, or human-reviewed ground truth. Changing the fixture
or thresholds requires an explicit baseline review and updated evidence.
