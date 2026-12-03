# Candidate evidence audit — 2026-12-03

> This is the earlier candidate-evidence snapshot. The executed acceptance and
> fixes are recorded in
> [`minimax-final-acceptance-20261203.md`](minimax-final-acceptance-20261203.md).

This dated snapshot reviews candidate evidence from the uncommitted
`eval-final-20261203` worktree at base `f721fc0`. It is not a merge, a current
release-status determination, or an acceptance sign-off. The prior worktree's
README, benchmark README, status changes and public Markdown/JSON aggregate
were inspected; their claims are attributed below rather than adopted as
independently verified results. Its raw experiment receipts and evaluators were
not independently rerun or audited for this snapshot.

## Evidence and limitations

- **Historical managed research:** the candidate aggregate's offline regrade
  reports 17 attempts: 0 `VERIFIED_COMPLETE`, 3
  `VERIFIED_PARTIAL_RESEARCH` and 14 `FAILED`. The MiniMax journal contributes
  8 attempts: 3 partial and 5 failed. Partial reports require review and have
  `admission_recommendation_verified=false`; three representative scopes are
  not a 3/3 full-completion rate. The earlier [MiniMax receipt](minimax-real-acceptance-20261201.md)
  describes the three partial scopes and retained failures; the 17-attempt
  recount itself remains a candidate aggregate pending independent raw-journal
  verification.
- **Context:** the candidate Qwen/Qwen2.5-7B-Instruct comparison reports
  full 5/16 versus compact 3/16, with prompt tokens 39,810 versus 41,009
  (+3.0%); it does not support total prompt-token savings on that run. Three
  incomplete arms with provider errors and unknown usage were excluded from
  paired scoring. The historical MiniMax comparison reports 5/8 in both arms
  and median holdout delta −917.5 tokens, with significance not established;
  these different-model results must not be pooled.
- **Skills:** the candidate aggregate reports 0/8 verified tasks in each arm,
  with 2,049 baseline versus 52,358 staged prompt tokens. Staged loading was
  reported by context hashes; no quality benefit was measured on this bounded
  model/task set. This does not prove Skills can never help.
- **Database identity:** the historical evaluation's `snapshot_sha256` is a
  hash of the database **path**, not database contents. It cannot establish
  data identity or integrity; use the separately recorded file hashes and their
  stated scope in the [historical evaluation](real-model-eval-20261202.md).
- **MiniMax synthetic preflight:** four local 2026-12-03 receipts for
  `MiniMax-M3.1-Flash` were inspected: text, JSON text, tool-call request, and
  tool-result follow-up. Each records HTTP 200 and the expected simple response;
  the last two are sequential turns, not two independent business tasks. These
  are synthetic endpoint/protocol checks, not a complete research task, product
  acceptance, or a model-quality evaluation. No new provider call was made for
  this audit.

## Isolated synthetic TaskRun attempts

The private `deepagents-py311-20261203` request journals and successful result
were inspected. These are separate attempts on the same synthetic demo scope
and `MiniMax-M3.1-Flash`, not additional attempts in the historical 17 above:

| Attempt | Recorded outcome |
| --- | --- |
| Direct connection | One request ended in `ConnectTimeout`; task `FAILED`, provider usage unknown and SQL recheck not confirmed. |
| Three-call budget | Three HTTP 200 model responses, then the next request was blocked by the three-request budget; task `FAILED` and SQL recheck not confirmed. |
| Completed | Four model requests, 9,579 prompt and 537 completion tokens reported by the provider; synthetic TaskRun `SUCCEEDED`. The recorded independent SQL receipt recheck returned `SUCCEEDED`. |

The request budgets differed (4, 3 and 10 respectively), so the outcomes are
not a controlled success-rate comparison. The successful run used synthetic
maker/checker identities and a virtual in-memory state backend without shell;
its result explicitly records `os_sandbox=false`. The isolated Python 3.11
environment was used to work around dependency conflicts, rather than establishing
the normal project environment works. Its currently installed packages pass
`uv pip check`; that check does not reconstruct or independently verify the
earlier conflict or workaround. The SQL recheck is a recorded result, not a
re-execution in this audit. This is a bounded synthetic TaskRun, not production
research, an OS-sandbox validation, or evidence of real admissions quality.

## Review and authorization boundary

The preceding aggregate is candidate evidence: source data rights, independent
Gold labels and reviewer attestation, provider billing reconciliation, real
admissions accuracy, production-like UAT, privacy and multi-tenant isolation,
capacity and operational acceptance remain unverified here. Synthetic tests
and historical partial reports cannot establish that all acceptance criteria
passed. No claim is made about current remote branch, issue, release or CI state.

Private raw receipts and third-party-derived data remain outside this document;
reading a candidate summary does not grant publication or redistribution rights.
Any external transfer, further model calls, independent review or production
validation requires the applicable authorization. Other concurrent worktree
changes were not reviewed as part of this audit.
