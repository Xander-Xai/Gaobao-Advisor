# Real-model business evaluation — 2026-12-02

Evidence class: real provider calls against an isolated third-party-derived
evaluation database (rights unverified, no publication). The model received
only consultation prompts and retrieved synthetic-corpus/SQL evidence, never raw
admission rows in this evaluation. Private receipts and case answers remain
outside Git. This is engineering evidence, not production acceptance.

## Final-freeze rerun (2026-12-02)

Code basis: final-freeze candidate `8ff3b4af51a0fcfad2f1541ffd23e4ec7fca8a90`.
`server/`, `quality/`, `config/`, `db/` and `knowledge/` are byte-identical to
the merged default-branch `cd68b4e` (PR #245 changed Java Catalog, scripts and
documentation only), so this receipt applies to the frozen Python answer path.
The frozen case set was rebuilt deterministically (SHA-256
`f961bebb993db12703eab3543482f15c6bc503baf4e9ddc39266c955cf7606ce`).
Evaluation database: isolated ETL copy restored from the frozen file
(SHA-256 `14a0853fdb8767ae34d5490c5bb5d1ff73dd8dd0373315beb49cd36907c87cbc`);
the source audit snapshot is SHA-256
`98aa3fa106494c748a0a25ac015711b01ab2b05d85af299c947cf361dd36f784`.
Provider/model: SiliconFlow `Qwen/Qwen3-8B`.

Command (private harness, real provider calls):

```bash
set -a && . ./siliconflow.env && set +a
python3 real_model_eval.py --split all --include-answer \
  --out evidence/final-governance-rerun-20261202.json
```

| Slice | Cases | Passed | Pass rate | Critical failures |
|---|---:|---:|---:|---:|
| SQL match | 15 | 15 | 100% | 0 |
| Edge / refusal | 10 | 10 | 100% | 0 |
| Multi-turn | 4 | 4 | 100% | 0 |
| Policy RAG | 10 | 10 | 100% | 0 |
| **Total** | **39** | **39** | **100%** | **0** |

- Development split 26/26; holdout split 13/13. The holdout figure is **not an
  independent generalization estimate**: `GAOBAO-REAL-RAG-018` is a holdout case
  that was used to direct the policy-fallback remediation. The remaining 12
  holdout cases were not individually tuned, but the whole set is owner-attested
  rather than independently gold-labeled.
- The 39/39 figure is the deterministic content/citation check on the frozen
  cases. It is not model accuracy, not an admissions-accuracy estimate and not a
  substitute for independent gold review.
- HTTP non-200: 0. Failure codes: none.
- Latency: p50 **33.4 s**, p95 **50.0 s**, max **114.1 s** (v3.1.0 baseline:
  p50 34.3 s, p95 63.1 s, max 324.1 s). The remaining latency is dominated by
  the provider draft; the diagnostic judge is capped at 8 s. Provider latency
  varies between runs, so these are single-run observations, not an SLA.
- Degraded: 30/39; review-required: 31/39. Review reasons in this rerun were
  dominated by deterministic numeric-attribution checks
  (`UNATTRIBUTED_NUMBER` 14, `UNVERIFIED_NUMERIC_CLAIM` 10), followed by
  `JUDGE_REJECTED` 9, `UNBOUND_SCHOOL_SCORE` 3, `JUDGE_UNAVAILABLE` 3 and
  `SYNTHETIC_SCHOOL_CLAIM` 1. Only 3 cases were flagged because the provider
  exceeded the 8 s diagnostic Judge budget; the rest are deterministic review
  flags. Deterministic hallucination detection still runs, and the draft is
  preserved only after the deterministic evidence/source gates pass.
- The five previously problematic policy cases all pass:
  `GAOBAO-REAL-RAG-018`, `-020`, `-021`, `-022`, `-024`. `-020` was rejected
  deterministically for naming synthetic demo institutions; `-021` was rejected
  for a generic answer with no retrieved-evidence overlap; both then used the
  extractive cited fallback.
- Receipt: private JSON, 39/39, SHA-256
  `1a2dc898997559bd28f66c2444ae602c33e27ae23a934d06afa7fcf2e04b9fd3`, kept
  outside Git because it contains bounded model answers. The earlier ledger
  quoted p50 30.7 s / p95 40.6 s / max 41.8 s / 31 degraded / 35 review, but no
  receipt for those values was retained; they are superseded by this receipt.
  The private harness's `snapshot_sha256` field is a digest of the database
  path, not its contents; use the file SHA-256 values above.
- Provider usage is now observable through the existing Prometheus registry for
  chat, Judge and Deep Agents calls (model, provider, input/output tokens,
  cached tokens, call count, latency). Cost is a local estimate only when an
  operator supplies a CNY rate card. The provider invoice remains
  `NOT_MEASURED`; no billing reconciliation was performed.

Boundaries are unchanged: the evaluation database has unverified
redistribution rights, the owner-chat attestation is not an independent
reviewer identity, and real admissions quality, provider billing, production
UAT and capacity/SLO are `NOT_MEASURED`. This is engineering evidence, not
production acceptance.

## Targeted Judge remediation after the frozen run

The full 39-case run above was not re-executed; the project freeze forbids a
second full evaluation. The diagnostic Judge failure was diagnosed and fixed on
representative cases only:

- Provider/model: SiliconFlow `Qwen/Qwen3-8B`.
- Root cause: the hybrid-reasoning model spent ~602 hidden reasoning tokens per
  Judge dimension (22.9 s on the first probe) and exceeded the 8 s whole-round
  diagnostic budget. The JSON was valid; this was provider compatibility, not
  parsing or evidence handling.
- Fix: Judge requests now send `enable_thinking: false` for Qwen3/QwQ models
  (`GAOBAO_JUDGE_DISABLE_THINKING=auto`) and fall back once if a provider rejects
  the vendor field. The deterministic evidence and safety gates are unchanged.
- Verification: 3 representative real-model cases completed in 2.8–5.4 s with all
  four dimensions scored and no `JUDGE_UNAVAILABLE`; the usage counters recorded
  provider input/output tokens, cached tokens and latency.
- This targeted check does not establish a new 39-case score and does not claim
  that the frozen 39/39 run was judge-scored.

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
