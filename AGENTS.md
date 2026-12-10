# Agent guidance — Gaobao Advisor

## Project and evidence boundaries

- Attribute implementation and evaluation claims to this repository only when
  supported by its source history. Keep upstream MIT attribution and the
  distinction between original implementation and later public maintenance.
- Resolve live default-branch, PR, Issue, Release and exact-SHA CI state before
  describing current delivery. Distinguish `IMPLEMENTED`, `INTEGRATED`,
  `VERIFIED`, `MERGED` and `PRODUCTION_VALIDATED`; synthetic tests never prove
  real model quality, data authorization, privacy compliance or production use.
- Keep `docs/PROJECT_STATUS.md` as the one current status ledger. Dated reports
  are immutable snapshots, not live status sources.

## Workspace and Git safety

- Inspect `git status`, remotes and worktrees before acting. Preserve all
  existing user changes. If the primary checkout is dirty or ambiguous, fetch
  without altering it and work in a separate worktree from the latest default
  branch.
- Never use `reset`, `clean`, destructive checkout, automatic stash, force-push
  or public-history rewriting to resolve unrelated changes. Do not remove a
  branch or worktree until its owner and contents are verified.
- Use focused commits and PRs. Before merge, inspect the complete diff and run
  the repository's required checks on the exact PR head. If a merge command
  times out, inspect PR state and default-branch history before retrying.

## Architecture constraints

- Ordinary Chat stays on the deterministic LangGraph consultation path; SQL
  facts and verified source receipts are authoritative. LLM prose, dialogue,
  memory and summaries cannot override them.
- Deep Agents is the single approved complex-research engine. Keep its private
  journal, immutable scope, independent operator approval and Worker lifecycle
  separate from synthetic TaskRun fixtures. A user request must not directly
  invoke a model or sandbox.
- No parallel engine, journal, queue or public arbitrary-shell path without an
  approved architecture change. Keep the bounded Sandbox limited to authorized
  admissions analysis and verify results outside the model.
- Preserve one Alembic head. Update OpenAPI and user/developer documentation
  when a public contract or configuration changes.

## Data, security and privacy

- Do not add real student records, private conversations, credentials or
  third-party corpora without documented permission and redistribution rights.
  Default fixtures and demo data must remain explicitly synthetic.
- Never log, commit or place API keys in build contexts, URLs, screenshots,
  fixtures or artifacts. Do not perform external model calls, paid actions or
  production deployment without explicit authorization.
- Treat prompts, model/tool output, imported data and persisted state as
  untrusted. Enforce identity, permissions, budgets and filesystem/network
  boundaries in code, not through model instructions.
- Follow [`SECURITY.md`](SECURITY.md) for private vulnerability reporting and
  [`PRIVACY.md`](PRIVACY.md) for session, snapshot, memory and deletion limits.

## Verification and reporting

- For documentation-only changes, validate links, anchors, commands, Mermaid
  and file references affected by the diff; run `git diff --check`.
- For Python/frontend changes, run focused tests and relevant lint/type/build
  checks. Runtime, schema, permission or Sandbox changes require the applicable
  integration, contract and security regressions. Prefer existing CI over
  duplicating broad local checks.
- Report the exact commands and results. Identify tests not run and their
  reason. Do not turn a plan, synthetic test, historical CI run or merged PR
  into a claim of real-world acceptance.
- Do not create dependencies, features, configuration surfaces or governance
  files merely to imitate another project; keep changes scoped to the request.

## Public repository and private-career boundary (mandatory)

This section governs every publication surface owned by this repository: tracked and untracked files, staged diffs, generated documentation, commits, branches, tags, releases, pull-request titles/bodies/comments/reviews, Issues and attachments, CI logs/artifacts, packages, container images, screenshots, and documentation sites.

### Content classification

Classify every new or changed artifact before it is committed or published:

- **PUBLIC_ENGINEERING** — source code, architecture and API contracts, reproducible engineering procedures, clearly synthetic fixtures, and factual test/evaluation evidence whose data, model, code SHA, environment, denominator, limitations, and redistribution rights are stated.
- **PRIVATE_CAREER** — CV/resume, cover letters, job applications, target-role/JD analysis, salary or recruiter information, interview question banks and answers, oral scripts, personal project narratives, personal contribution/experience claims, job-search strategy, and private career-planning records. These do not belong in a public engineering repository.
- **RESTRICTED_CONFIDENTIAL** — employer/customer internal documents, non-public conversations or records, personal data, credentials, secrets, proprietary source data, licensed material without redistribution rights, and any data whose publication permission is not established. These must not be committed.
- **MIXED** — an artifact containing both public engineering facts and private-career or restricted material. Split it into separate artifacts; retain only independently supportable, redistributable engineering facts in public.

### Mandatory publication rules

1. The default publication scope is **PUBLIC_ENGINEERING only**. Never place PRIVATE_CAREER, RESTRICTED_CONFIDENTIAL, or unsplit MIXED content in this repository.
2. Do not create, copy, regenerate, rename, or link private career artifacts here. Do not expose the name, URL, filesystem path, branch, or file listing of a private career workspace in public files, PRs, Issues, logs, or release notes.
3. Do not infer personal authorship, employment, job title, employer deployment, ownership, or individual contribution from repository presence. Publish personal attribution only when the Owner explicitly approves the exact wording and supporting evidence; do not imply that current public maintenance proves historical employment-time delivery.
4. Preserve negative results, denominators, provenance, code/data/model fingerprints, and limitations. Never rewrite or selectively omit engineering evidence to improve a resume, interview narrative, or public impression.
5. Synthetic, licensed, public-source, and production data/results must remain clearly distinguished. A public URL does not by itself establish redistribution rights.
6. Before commit, push, PR creation/update, release, or artifact publication, inspect the complete staged diff and all generated outputs and PR/release metadata. Run existing repository secret, license, redistribution, and public-boundary checks where available; also perform a human content-classification review because automated secret scanners do not detect private career narratives. If any changed artifact is PRIVATE_CAREER, RESTRICTED_CONFIDENTIAL, or unresolved MIXED, stop publication and split or relocate it first.
7. Record the gate as **PASS**, **BLOCKED_PRIVATE_CAREER**, **BLOCKED_CONFIDENTIAL_OR_UNLICENSED**, **BLOCKED_MIXED_CONTENT**, or **UNKNOWN**. Do not report PASS when a required scan or manual review was skipped.
8. If a task explicitly requires interview or career material, create it in an Owner-approved private workspace. If the private destination is unknown, ask before creating or copying the artifact. A public repository is not a fallback destination.

### Historical exposure and remediation

Deleting a file in a new commit does not remove it from prior commits, tags, releases, pull-request diffs, caches, mirrors, or other clones. Treat discovered pre-existing exposure as **HISTORICAL_EXPOSURE**: inventory the exact paths, refs, PRs, releases, and affected content; preserve the source and its hashes; and propose a separate remediation plan. Do not silently delete source material, rewrite public history, force-push, delete tags/PRs, or request cache purges. Each such action requires separate explicit Owner authorization, an impact analysis, and a rollback/recovery plan. Do not claim external copies have been erased when they cannot be verified.

### Documentation ownership

Keep this `AGENTS.md` section as the canonical instruction for coding agents. Put product-level publication scope in an existing authoritative `SPEC.md` when one exists; do not create a duplicate specification solely to repeat these rules. Keep README navigation concise and do not create parallel governance ledgers or scanners without an evidenced need.

### Admissions and personal-career boundary

For this repository, default demo and benchmark admissions data must remain synthetic. Never publish identifiable student/family records, private consultation conversations, non-public school/admissions datasets, operator credentials, private research reports, or source data without documented rights. Interview evidence packs, resumes, personal project narratives, interview scripts, job-search records, and personal employment/contribution claims are PRIVATE_CAREER and belong only in an Owner-approved private workspace.
