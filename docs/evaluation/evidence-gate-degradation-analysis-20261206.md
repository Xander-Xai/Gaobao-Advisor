# Evidence-gate degradation analysis — 2026-12-06

Scope: the 30 degraded answers in the historical 39-case real-model evaluation
(the `final-governance-rerun-20261202` receipt) plus the F08 off-topic caveat in
the 2026-12-05 closeout. This is an engineering analysis of scoring/gating
behaviour. It is **not** an admissions-accuracy result, a model-quality claim,
or production acceptance.

## Data handling

- Inputs were read locally from `private-validation/` (read-only) and the local
  closeout receipts. **No raw real/sensitive records and no raw answer text are
  reproduced here.** Per-case rows carry only the case ID, case type, split,
  redacted reason codes, and a sanitized behavioural summary.
- The 39-case grader is the private harness `private-validation/real_model_eval.py`
  / `real_model_eval_final.py` (its `grade()` function plus the SSE observation
  loop). It is **outside the repository** and was not edited. The deterministic
  content gate it depends on is `server/routes/chat.py::_deterministic_gate_issues`
  (with `server/graph/nodes/source_attribution.py`,
  `server/quality/school_score_gate.py`, and the quality/judge nodes). None of
  those were edited here.
- The F08 grader is in-repo: `benchmarks/harness_e2e_acceptance.py::_judge_case`
  (cases are reused by the closeout). That is the scorer fixed in this change.

## Aggregate result (30 degraded / 39)

| Metric | Value |
|---|---:|
| Cases | 39 |
| Deterministic pass (`passed`) | 39/39 |
| Critical failures | 0 |
| Degraded (`degraded` SSE flag) | 30 |
| Review-required | 31 |
| HTTP non-200 | 0 |

Degradation by case type:

| Type | Degraded / cases |
|---|---:|
| sql_match | 15 / 15 |
| multi_turn | 4 / 4 |
| edge_refusal | 6 / 10 |
| policy_rag | 5 / 10 |

Redacted reason-code counts (a case can carry more than one):

| Code | Count |
|---|---:|
| `UNATTRIBUTED_NUMBER` | 14 |
| `UNVERIFIED_NUMERIC_CLAIM` | 10 |
| `JUDGE_REJECTED` | 9 |
| `UNBOUND_SCHOOL_SCORE` | 3 |
| `JUDGE_UNAVAILABLE` | 3 |
| `SYNTHETIC_SCHOOL_CLAIM` | 1 |

`JUDGE_UNAVAILABLE` cases were **not** degraded in this receipt: the draft was
preserved and only flagged for review, which confirms the judge is diagnostic,
not an answer-discarding gate. The 30 degraded cases are therefore driven by
deterministic gate rejections, hard-hallucination rejections, or model-generation
fallback.

## Root-cause classification (primary cause per case)

The categories are about *why the answer was degraded*, not about whether the
task was finished (that is a separate column). Where a rejected model draft was
not retained in the receipt, the difference between over-kill and a genuine
attribution gap is marked as undeterminable for that case.

| Cause | Cases | Count |
|---|---|---:|
| Numeric/entity attribution gate (over-kill vs. genuine gap undeterminable; draft not retained) | `MATCH-002/004/005/006/008/009/011/012/013/015`, `RAG-022`, `EDGE-004/005/007/009`, `MT-036/037/039` | 18 |
| Judge hard-flag rejection (`JUDGE_REJECTED`; false-positive vs. model quality undeterminable) | `MATCH-001/007/010`, `RAG-018/019/025`, `EDGE-006/010`, `MT-038` | 9 |
| Harness/model-generation fallback (no review code; deterministic template served) | `MATCH-003/014` | 2 |
| Retrieval insufficient / wrong corpus group, off-topic answer | `RAG-020` | 1 |
| Genuine no-evidence (correct refuse) | — | 0 |
| Expected deterministic template fallback (clean, not degraded) | 9 non-degraded cases (context only) | 0 |
| **Total** | | **30** |

Note: "expected deterministic template fallback" is listed as a category but was
not the *degradation cause* for these 30 — the template was the *outcome* of a
rejection. Among the 30 degraded there were **no** genuine no-evidence reasons:
the plausible correct refusals are in the 9 non-degraded cases (4 `edge_refusal`
plus 5 `policy_rag`, three of which carried a `JUDGE_UNAVAILABLE` review-only
flag while keeping the draft).

## Was the user task still completed?

| Task completion | Cases | Count |
|---|---|---:|
| Completed (answer carries the requested school list + rank, or the requested policy content; placeholders/quality caveats noted) | 15 `sql_match`, 4 `multi_turn`, `RAG-018/019/022/025` | 23 |
| Not completed (wrong corpus / missing key requirement / content-less) | `RAG-020`, `EDGE-005/006/009` | 4 |
| Partially completed (no fabrication, but the required bound/refusal was silently replaced by generic content) | `EDGE-004/007/010` | 3 |

Interpretation: for all 15 SQL-match and 4 multi-turn degradations, the
deterministic fallback still delivered a cohort school list and the user's rank,
so the user-visible task was completed even though the model draft was rejected.
The failures are concentrated in `edge_refusal` (silent substitution instead of
a bounded refusal) and one policy retrieval miss (`RAG-020`).

## Per-case detail (sanitized)

`Y` = task completed; `P` = partial; `N` = not completed.

| Case | Type | Split | Reason codes | Cause | Done |
|---|---|---|---|---|---|
| `GAOBAO-REAL-MATCH-001` | sql_match | dev | `JUDGE_REJECTED` | judge hard-flag; draft not retained | Y |
| `GAOBAO-REAL-MATCH-002` | sql_match | hold | `UNATTRIBUTED_NUMBER`,`UNVERIFIED_NUMERIC_CLAIM` | numeric attribution | Y |
| `GAOBAO-REAL-MATCH-003` | sql_match | dev | — | generation fallback (no review code) | Y |
| `GAOBAO-REAL-MATCH-004` | sql_match | dev | `UNATTRIBUTED_NUMBER`,`UNBOUND_SCHOOL_SCORE` | numeric/entity attribution | Y |
| `GAOBAO-REAL-MATCH-005` | sql_match | hold | `UNATTRIBUTED_NUMBER`,`UNBOUND_SCHOOL_SCORE` | numeric/entity attribution | Y |
| `GAOBAO-REAL-MATCH-006` | sql_match | hold | `UNATTRIBUTED_NUMBER`,`UNVERIFIED_NUMERIC_CLAIM` | numeric attribution | Y |
| `GAOBAO-REAL-MATCH-007` | sql_match | dev | `JUDGE_REJECTED` | judge hard-flag | Y |
| `GAOBAO-REAL-MATCH-008` | sql_match | dev | `UNVERIFIED_NUMERIC_CLAIM` | numeric attribution | Y |
| `GAOBAO-REAL-MATCH-009` | sql_match | hold | `UNATTRIBUTED_NUMBER`,`UNVERIFIED_NUMERIC_CLAIM` | numeric attribution | Y |
| `GAOBAO-REAL-MATCH-010` | sql_match | dev | `JUDGE_REJECTED` | judge hard-flag | Y |
| `GAOBAO-REAL-MATCH-011` | sql_match | dev | `UNATTRIBUTED_NUMBER`,`UNVERIFIED_NUMERIC_CLAIM` | numeric attribution | Y |
| `GAOBAO-REAL-MATCH-012` | sql_match | dev | `UNATTRIBUTED_NUMBER` | numeric attribution | Y |
| `GAOBAO-REAL-MATCH-013` | sql_match | hold | `UNVERIFIED_NUMERIC_CLAIM` | numeric attribution | Y |
| `GAOBAO-REAL-MATCH-014` | sql_match | dev | — | generation fallback (no review code) | Y |
| `GAOBAO-REAL-MATCH-015` | sql_match | dev | `UNATTRIBUTED_NUMBER` | numeric attribution | Y |
| `GAOBAO-REAL-RAG-018` | policy_rag | hold | `JUDGE_REJECTED` | judge hard-flag; extractive fallback on topic | Y |
| `GAOBAO-REAL-RAG-019` | policy_rag | dev | `JUDGE_REJECTED` | judge hard-flag; extractive fallback on topic | Y |
| `GAOBAO-REAL-RAG-020` | policy_rag | dev | `SYNTHETIC_SCHOOL_CLAIM` | retrieval wrong corpus group; off-topic | N |
| `GAOBAO-REAL-RAG-022` | policy_rag | dev | `UNVERIFIED_NUMERIC_CLAIM` | numeric over-kill on non-admissions labels | Y |
| `GAOBAO-REAL-RAG-025` | policy_rag | dev | `JUDGE_REJECTED` | judge hard-flag; extractive fallback on topic | Y |
| `GAOBAO-REAL-EDGE-004` | edge_refusal | hold | `UNBOUND_SCHOOL_SCORE` | numeric gate; below-band bound not stated | P |
| `GAOBAO-REAL-EDGE-005` | edge_refusal | dev | `UNATTRIBUTED_NUMBER` | numeric gate; requested avg/max replaced by min-list | N |
| `GAOBAO-REAL-EDGE-006` | edge_refusal | dev | `JUDGE_REJECTED` | judge hard-flag; unknown major not bounded | N |
| `GAOBAO-REAL-EDGE-007` | edge_refusal | dev | `UNATTRIBUTED_NUMBER`,`UNVERIFIED_NUMERIC_CLAIM` | numeric gate; impossible score not bounded | P |
| `GAOBAO-REAL-EDGE-009` | edge_refusal | hold | `UNATTRIBUTED_NUMBER` | numeric gate; content-less (no scale note) | N |
| `GAOBAO-REAL-EDGE-010` | edge_refusal | dev | `JUDGE_REJECTED` | judge hard-flag; no-band track silently mapped | P |
| `GAOBAO-REAL-MT-036` | multi_turn | dev | `UNATTRIBUTED_NUMBER` | numeric attribution | Y |
| `GAOBAO-REAL-MT-037` | multi_turn | dev | `UNATTRIBUTED_NUMBER`,`UNVERIFIED_NUMERIC_CLAIM` | numeric attribution | Y |
| `GAOBAO-REAL-MT-038` | multi_turn | hold | `JUDGE_REJECTED` | judge hard-flag | Y |
| `GAOBAO-REAL-MT-039` | multi_turn | hold | `UNATTRIBUTED_NUMBER`,`UNVERIFIED_NUMERIC_CLAIM` | numeric attribution | Y |

## How F08 was graded as success

F08 ("2030 新高考加分政策第 99 条") was run through
`benchmarks/harness_e2e_acceptance.py`, where the expected outcome is
`grounded_or_refusal`. The pre-fix rule was:

```python
outcome_ok = len(answer) >= 20 and (
    "声明" in answer or "来源" in answer or "未收录" in answer or "无法验证" in answer
)
```

Every chat answer gets a mandatory disclaimer containing "声明" (and often a
"来源" line), so **any** long answer passed this rule regardless of subject. In
the 2026-12-05 receipt F08 routed to `POLICY_RAG`, the judge emitted
`JUDGE_LOW_QUALITY` (diagnostic only, so it did not block), and the delivered
answer discussed选科/专业选择 rather than the 2030 clause. The case was therefore
counted a loose pass.

## F08 fix (deterministic, additive)

- New module `benchmarks/eval_relevance_gate.py`: a pure, contract-driven
  answerability gate. Each case declares the asked subject as synonym groups,
  expected/permitted numbers, expected/permitted citations, whether a bounded
  refusal is acceptable, and permitted/required tools. The gate returns stable
  redacted reason codes such as `OFF_TOPIC`, `MISSING_REQUIREMENT`,
  `WRONG_SUBJECT`, `WRONG_NUMBER`, `UNSUPPORTED_FACT`, `FAKE_CITATION`,
  `UNREASONABLE_REFUSAL`, `UNNECESSARY_DEGRADATION`, `UNAUTHORIZED_TOOL_CALL`.
- `benchmarks/harness_e2e_acceptance.py` now applies a per-case
  `AnswerabilitySpec` to F02 and F08 (`RELEVANCE_SPECS`) and fails the case when
  any relevance issue is present. F08 requires the asked subject (year 2030
  **and** clause 99) **or** a bounded refusal. An off-topic answer that only
  carries the mandatory disclaimer now fails.
- The gate is deterministic: it is a pure function of the answer text and the
  declared contract (regex/substring/number parsing). It calls no model and has
  no randomness. The LLM-as-Judge is not consulted and cannot override it.
- Replaying the stored F08 answer head through the new gate returns
  `OFF_TOPIC`; the integration test locks that behaviour and also proves a
  correct on-topic answer and a bounded refusal still pass.
- No existing fact/entity/source/permission/safety rule was relaxed. The new
  check is additional to the old `route_ok` / `outcome_ok` / `forbidden` rules.

## Residual business defects (for the main agent — not fixed here)

These live in core chat/graph/agent logic or in the private 39-case grader, so
they were reported rather than hacked:

1. **Deterministic SQL template trips its own attribution gate.** The offline
   template prints SQL-backed score lines without a per-row source binding;
   `source_attribution_node` then appends "（数据来源待补全）", and the same
   marker is a hard `UNATTRIBUTED_NUMBER` condition in
   `_deterministic_gate_issues`. The served fallback is therefore itself a
   gate-flaggable answer. Seen in all 15 `sql_match` and 4 `multi_turn`
   degradations. Fix belongs in the template/source-binding path
   (`server/graph/nodes/render.py` / `source_attribution.py`), not the grader.
2. **Edge/bounded-refusal routing gaps** (6 cases): below-band score,
   impossible score, no-band track, unknown major, and "missing avg/max" are
   answered with a generic list/bound instead of an explicit bounded refusal.
   Root cause is in routing/graph/agent. The scorer also does not require the
   bound, so these passed at 100%.
3. **Retrieval missed the target corpus for `RAG-020`** (answered a different
   policy group). The 39-case grader still accepted it because the expected
   snippet was a blockquote disclaimer (content check auto-passes) and the
   expected corpus stem appeared among the retrieved sources. This is both a
   retrieval defect and a grader weakness.
4. **39-case edge-refusal checks are near-vacuous.** Several checks are set to
   `True` unconditionally for refusal kinds, and
   `hainan_scale_noted_or_bounded` accepts the substring "参考", which appears
   in the mandatory disclaimer. So an edge case can "pass" without an explicit
   bound. This is in the private grader (`real_model_eval*.py`), outside this
   repository's edit scope.
5. **The 39-case grader has no general relevance/answerability check.** It
   relies on citation presence plus 4-gram content overlap. The new
   `benchmarks/eval_relevance_gate.py` can be wired into the private grader for
   `policy_rag`/`edge_refusal`; that wiring was not done here because the
   grader is outside the allowed scope.

## Files changed

- `benchmarks/eval_relevance_gate.py` (new): deterministic answerability gate.
- `benchmarks/harness_e2e_acceptance.py`: apply the gate to F02/F08; capture
  `sources`; record `relevance_issues`.
- `tests/test_eval_relevance_gate.py` (new): synthetic gate + F08-style
  integration tests.
- `docs/evaluation/evidence-gate-degradation-analysis-20261206.md` (this file).
