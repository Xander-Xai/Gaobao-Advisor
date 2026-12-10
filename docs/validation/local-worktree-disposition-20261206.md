# Local worktree and evidence disposition (2026-12-06)

Read-only inventory of the Gaobao-Advisor worktrees and local evidence on this
host. This is a disposition ledger, not a cleanup log: **nothing with unique
unmerged content was deleted.** The active PR worktree is
`<local-workspace>/final-remediation-20261206`
(`governance/final-remediation-20261206`, HEAD `df2d5f6`, PR #258).

Baselines: `origin/master` = `f35cadc`; `df2d5f6` is 4 ahead / 0 behind.

## Disposition

| Worktree | Branch / HEAD | State | Unique content | Disposition |
|---|---|---|---|---|
| `final-remediation-20261206` | `governance/final-remediation-20261206` / `df2d5f6` | dirty (active PR) | 4 commits + hard/dynamic eval artifacts | **KEEP** (active PR) |
| `gaobao-advisor` (primary) | `master` / `2f481c5` | 31 M / 14 ? | MySQL-backup tooling, monitoring stack, release workflow, business-eval gate exist in **no ref**; 71 behind | **KEEP + PRESERVE** (commit/archive before any cleanup) |
| `bplus-20261205` | `governance/bplus-20261205` / `bfb4501` | 3 M | dirty `docs/validation/harness-e2e-20261205.md` not in master | **PRESERVE_ARCHIVE** (commits covered by #252/#253) |
| `closeout-20261205` | `governance/final-closeout-20261205` / `0925ae8` | clean | none | **COVERED_BY_MAIN** |
| `eval-final-20261203` | `eval/final-20261203` / `f721fc0` | 3 M / 2 ? | `docs/validation/final-evidence-round-20261203.*` | **PRESERVE_ARCHIVE** |
| `final-b-lite-20261206` | `docs/v3.3.0-freeze` / `b640f5d` | 12 ? | 12 untracked eval artifacts | **PRESERVE_ARCHIVE** (commit patch-equivalent upstream) |
| `gaobao-final-delivery` | detached / `baff764` | 4 ? | 4 commits (memory governance), migration, model pricing | **PRESERVE_ARCHIVE** (detached HEAD orphan risk) |
| `minimax-enhancement-20261203` | `release/3.1.5-docs` / `90e50f7` | 1 M / 1 ? | unique adapter timeout edit | **PRESERVE_ARCHIVE** |
| `gaobao-minimax-acceptance` | independent clone / `d98853c` | clean | local commit `5570894` absent from main | **PRESERVE_ARCHIVE** |
| `takeover-master-20261202` | broken gitfile | unrecoverable git | `.env.full` plaintext (secure first); content reachable at `7aed777` | **NO_VALUE_ARCHIVE** (secure secret) |
| `validation-worktree` | plain copy (no `.git`) | n/a | 2 nginx files duplicated | **NO_VALUE_ARCHIVE** |
| `<local-evidence-archive>` | plain dir | n/a | load/eval evidence (load-ci, research-eval) | **PRESERVE_ARCHIVE** |

Out-of-repo evidence: `<local-evidence-archive>` (~160M), `<local-archive>/audit` (~290M),
`<local-archive>/archives` (explicit manifest). Keep; do not bulk-delete.

## Rules applied

- A worktree with unique unmerged content is `PRESERVE_ARCHIVE`, never delete.
- `COVERED_BY_MAIN` means every touched path is reachable from `origin/master`
  or `df2d5f6`; it is still not deleted automatically.
- Secrets (`.env.full`, `gaobao-security-quarantine`) must be secured or
  quarantined before any removal.
- No branch, worktree or stashed content was removed during this round.

## Highest-risk items

1. Primary `gaobao-advisor` checkout: unique MySQL-backup, monitoring,
   release-workflow and business-eval files exist only in the working tree.
2. `gaobao-final-delivery`: detached HEAD with 4 unmerged commits.
3. `takeover-master-20261202`: broken `.git` plus a plaintext `.env.full`.
