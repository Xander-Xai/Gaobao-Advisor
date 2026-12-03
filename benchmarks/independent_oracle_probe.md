# Offline structured-fact Oracle challenge

Run from the repository root:

```bash
python3 -m benchmarks.independent_oracle_probe
python3 -m pytest benchmarks/test_independent_oracle_probe.py -q --no-cov
ruff check benchmarks/independent_oracle_probe.py benchmarks/test_independent_oracle_probe.py
```

The script prints a complete per-case JSON report and a SHA-256 of its
canonicalized inputs and labels. It requires no database, model, network, or
private data. Its invented facts and case labels were written for this probe;
they are not copied from the historical evaluation. Labels are authored
separately from the grader and tool observations, but the author inspected
the grader before constructing challenges. Thus the cases are deliberately
adversarial, **not** an unseen holdout; they are not independently reviewed or
owner-attested (`CANDIDATE_NOT_ATTESTED`). They do not establish the truth of
real admissions facts, model quality, production exploitability, or security.

The object under test is `benchmarks.harness_answer_eval.grade_structured_facts`,
not a second independent model judge. Cases cover order/format variations,
multiple observations, extra/missing/duplicated facts, wrong values and
citations, envelope validity, and selected malformed observation/type
boundaries. Expected validity of repeated identical facts is a deliberately
specified multiset convention for this probe, not a domain-wide policy.

## Before-fix local snapshot

On base commit `f721fc0caad79df5f1a07549348690c94766c78d`, with the probe
uncommitted, suite digest
`9d4024f08ded37f53bfbc4ce0d6b789861bf2f6d8f0fb8ebba2a859d64299a7b`:

| Expected validity | Rejected | Accepted | Exception | Total |
| --- | ---: | ---: | ---: | ---: |
| Invalid (positive) | 29 TP | 2 FN | 1 | 32 |
| Valid (negative) | 0 FP | 12 TN | 0 | 12 |

Exceptions are neither successful rejections nor accepts and remain in the
full denominator: explicit rejection 29/32, false acceptance 2/32, exception
1/32, false rejection 0/12. These are descriptive counts, not statistical
estimates. Every attempted case is retained in the printed report.

The exceptions and false accepts are boundary probes:

* `source-list-string-substring`: a malformed string `source_ids` allows a
  substring match instead of requiring a list member (false acceptance).
* `null-source-list`: `source_ids: null` raises `TypeError` instead of returning
  a scored rejection. The surrounding caller's error handling is not tested.
* `numeric-bool-confusion`: Python equality treats `true` as equal to `1`
  (false acceptance). This case intentionally uses an integer expected value,
  outside the function's `list[dict[str, str]]` type annotation; it tests
  runtime handling of out-of-contract input, not compliant string-only facts.

Neither malformed observation values nor numeric oracle values have been shown
to be reachable from the actual production or benchmark tool chain. No
remediation or production impact is claimed by this probe.

## After-fix local snapshot

On the same base commit with the scorer fix uncommitted, the same suite digest
and full set of 44 inputs were rerun. The explicit invalid-answer rejection
count was 32/32, false accepts 0/32, exceptions 0/32 and false rejects 0/12.
The two malformed citation cases now return `citation_not_bound_to_fact`;
the boolean/integer mismatch returns `fact_mismatch` and
`expected_fact_missing`. The original before-fix snapshot above is retained
as historical evidence, not overwritten or pooled with this result.

The scorer requires citation IDs to be a list of strings and compares the
claimed and observed values with type-sensitive recursive equality. Correct
numeric facts of identical types remain accepted, although numeric expected
values are outside the annotated string-only oracle contract. Seven focused
boundary checks failed before the fix and passed after it. These results cover
only this intentionally adversarial synthetic suite; the 44/44 result is not a
real-world accuracy or production security claim.
