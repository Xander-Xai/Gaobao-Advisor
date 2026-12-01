# Real-model business evaluation — 2026-12-02

Evidence class: real provider calls against an isolated third-party-derived
evaluation database (rights unverified, no publication). The model received
only consultation prompts and retrieved synthetic-corpus/SQL evidence, never raw
admission rows in this evaluation. Private receipts and case answers remain
outside Git. This is engineering evidence, not production acceptance.

## Final governance run (2026-12-02)

Code basis: the governance closeout tree that adds the evidence-grounded policy
fallback, one bounded retry for empty provider streams, deterministic
knowledge-answer grounding/synthetic-entity gates, and an 8 s whole-round judge
budget. Provider/model and the isolated evaluation database are unchanged from
the prior run below; the frozen source snapshot was copied before the run.

| Slice | Cases | Passed | Pass rate | Critical failures |
|---|---:|---:|---:|---:|
| SQL match | 15 | 15 | 100% | 0 |
| Edge / refusal | 10 | 10 | 100% | 0 |
| Multi-turn | 4 | 4 | 100% | 0 |
| Policy RAG | 10 | 10 | 100% | 0 |
| **Total** | **39** | **39** | **100%** | **0** |

- Development split 26/26; holdout split 13/13.
- HTTP non-200: 0. Failure codes: none.
- Latency: p50 **30.7 s**, p95 **40.6 s**, max **41.8 s** (prior baseline:
  p50 34.3 s, p95 63.1 s, max 324.1 s). The remaining latency is dominated by
  the provider draft; the diagnostic judge is capped at 8 s.
- Degraded: 31/39; review-required: 35/39. Most carry `JUDGE_UNAVAILABLE`
  because the provider is slower than the 8 s diagnostic budget. Deterministic
  hallucination detection still runs, and the draft is preserved only after the
  deterministic evidence/source gates pass.
- The five previously problematic policy cases all pass:
  `GAOBAO-REAL-RAG-018`, `-020`, `-021`, `-022`, `-024`. `-020` was rejected
  deterministically for naming synthetic demo institutions; `-021` was rejected
  for a generic answer with no retrieved-evidence overlap; both then used the
  extractive cited fallback.
- Provider usage and cost remain `NOT_REPORTED_BY_CHAT_ENDPOINT` /
  `NOT_MEASURED`; no invoice reconciliation was performed.

Boundaries are unchanged: the evaluation database has unverified
redistribution rights, the owner-chat attestation is not an independent
reviewer identity, and real admissions quality, provider billing, production
UAT and capacity/SLO are `NOT_MEASURED`. This is engineering evidence, not
production acceptance.

## Prior frozen run (v3.1.0 baseline, before this round)

### Code and data basis

- Answer path: default branch `master` at `004c15cc8222bdeb66493b9a572a8eaec8106545`
  (PR #234). The subsequent #235/#236 changes touch Java ingress, the Docker
  sandbox benchmark and release documentation only; `server/`, `quality/`,
  `config/`, `db/` and `knowledge/` on the evaluated tree are identical to that
  SHA.
- Provider / model: SiliconFlow `Qwen/Qwen3-8B`.
- Cases: 39 owner-attested cases (15 SQL match, 10 policy RAG, 10 edge/refusal,
  4 multi-turn) from the frozen case set, SHA-256
  `f961bebb993db12703eab3543482f15c6bc503baf4e9ddc39266c955cf7606ce`.
- Evaluation DB: isolated ETL copy with personal tables emptied, snapshot
  SHA-256 `5c2c0bb3d6ccca88d5d877d8242fdbdd8e596341021e68ad2193fc009113b796`.
  The frozen source file was copied before the run; the working copy was not
  used as the frozen baseline.
- Grading: deterministic SQL/Python oracles over an independent projection;
  LLM Judge results are diagnostic only. Expectations were never derived from
  candidate output.

### Frozen full run

All 39 cases ran (3 before a process restart, 36 after resuming from the same
receipt). One full run was executed; no failing case was silently dropped.

| Slice | Cases | Passed | Pass rate | Critical failures |
|---|---:|---:|---:|---:|
| SQL match | 15 | 15 | 100% | 0 |
| Edge / refusal | 10 | 10 | 100% | 0 |
| Multi-turn | 4 | 4 | 100% | 0 |
| Policy RAG | 10 | 7 | 70% | 0 |
| **Total** | **39** | **36** | **92.31%** | **0** |

- Development split: 24/26. Holdout split: 12/13.
- Failure codes: `policy_content_missing` ×3. No fabricated school, fabricated
  score, wrong rank, stale multi-turn answer, admission guarantee or uncited
  claim was observed.
- HTTP non-200: 0.
- Latency: p50 34.3 s, p95 63.1 s, max 324.1 s.
- Degraded answers: 33/39. These carry the `JUDGE_UNAVAILABLE` review flag
  because the diagnostic Judge exceeded its 20 s per-dimension budget. The code
  path preserves the draft that already passed deterministic evidence/source
  gates; it does not replace it with a content-less template. This is verified
  by `tests/test_chat_final_answer_integrity.py` and
  `tests/test_chat_review_queue.py`.
- Provider usage and cost: `NOT_REPORTED_BY_CHAT_ENDPOINT` / `NOT_MEASURED`. No
  invoice reconciliation was performed.

### Failure and retry record

The three failed cases were retried once in a separate receipt (the allowed
single provider-error retry); the frozen full-run receipt was not overwritten.

| Case | Split | Frozen run | One retry | Observation |
|---|---|---|---|---|
| `GAOBAO-REAL-RAG-018` | holdout | `policy_content_missing` | fail | Empty model draft twice; conservative template cites sources but omits the requested course-requirement content. |
| `GAOBAO-REAL-RAG-022` | development | `policy_content_missing` | **pass** | First attempt returned an empty draft; retry produced a grounded answer. Transient empty-response behaviour. |
| `GAOBAO-REAL-RAG-024` | development | `policy_content_missing` | fail | Empty model draft twice; template omits the rank/one-score-one-rank definitions. |

Reporting both denominators: the frozen full run is **36/39 (92.31%)**; with the
single allowed retry the observed outcome is **37/39 (94.87%)**. The unresolved
two are content omissions, not critical-failure or fact-fabrication classes.

### Boundaries

- The evaluation database has unverified redistribution rights; results are not
  publishable as real admissions accuracy.
- The owner-chat attestation is not an independent reviewer identity.
- Provider billing, real-user effect, Context A/B benefit, production UAT,
  capacity/SLO and multi-tenant isolation remain `NOT_MEASURED`.
- This result does not close Issues #104, #147, #204, #216, #219 or #220 and
  does not establish `PRODUCTION_VALIDATED`.
