# Changelog

Notable changes are recorded here. Unreleased changes are not a release and do
not imply production validation. The application version is maintained in
`server/__init__.py`; published tags and GitHub Releases are tracked separately.

## v3.4.5 — released (2026-12-29, tag `v3.4.5` → `8ed96f1`, PR #286–#290)

Published GitHub Release:
[`v3.4.5`](https://github.com/Xander-Xai/Gaobao-Advisor/releases/tag/v3.4.5)
(`ghcr.io/xander-xai/gaobao-advisor@sha256:c9c2f05873a7e2b6a2a1993bcfdd366ea606141520311447ae92020e9de890e6`,
Cosign keyless OIDC signature, CycloneDX SBOM asset
`sbom-8ed96f1e9207bb067ee0fd7e4ecd30c4a257e486.json`
`sha256:12a8c87303abbc47f3fcfea80b9ed4e4a4b5c36bdc113340d7f226f747bd51bf`).
Maintenance and supply-chain hardening patch release on top of `v3.4.4`.
Production remains **HOLD** (`#104/#147/#204/#216/#219/#220` OPEN).

- **Hygiene & CI (`PR #286`, `10a694a`):** added `migrations/**` trigger paths
  to `.github/workflows/java-services.yml`, added
  `tests/test_research_reliability_20261206.py` to the `deepagents-sdk` CI job,
  removed dead skip in `tests/test_agent_core.py`, fixed `ws` HIGH advisory in
  `frontend/package-lock.json`, and documented Ruff `target-version = "py310"`
  floor rationale in `pyproject.toml`.
- **Dead-code & observability cleanup (`PR #287`, `6b464db`):** logged warnings
  instead of silent `except Exception: pass` in
  `server/graph/nodes/question.py` and `quality/knowledge_loader.py` (fallback
  unchanged); aligned `research_supervisor.poll_once` docstring (`1..3` batch)
  and cleanly awaited cancelled task on shutdown timeout; synced
  `db/models.py` docstring (`13` → `25` ORM tables); removed zero-reference
  `legacy/logger.py`, `skills/bootstrap.py`, `db/pagination.py`,
  `data/api_coverage_test.json`, and stale `data/checkpoint_plans.json` (adding
  `data/checkpoint_*.json` to `.gitignore`); removed stale `[mypy-reportlab.*]`
  from `mypy.ini`; added `tests/test_p2_hygiene_regressions.py`.
- **Scripts index & container supply chain (`PR #288`, `59c17f7`):** added
  `scripts/README.md` indexing all 50 tracked scripts (18 Active / 11
  Verification & benchmark / 21 Historical one-off, no bulk deletion);
  regenerated `requirements.lock` with `--generate-hashes` (94/94 packages
  unchanged, 2,820 SHA-256 hashes), updated `Makefile` `lock:` and `Dockerfile`
  `--require-hashes`; pinned `python:3.11-slim@sha256:460ebf263e489b10d56154d7e3f4380623a3dbbb28c1c71d49a0a9766864801d`
  across `Dockerfile`, `Dockerfile.research-worker`, and `Dockerfile.sandbox`
  (preserving `Dockerfile.sandbox` zero-`RUN` boundary, strengthened in
  `tests/test_sandbox_image_boundary.py`); added `apt-get upgrade -y` to
  `Dockerfile.research-worker`; updated `_PIN` in
  `tests/test_dependency_policy.py` for hash-pinned continuation lines.
- **Frontend dev audit (`PR #289`, `e0c643c`):** bumped `jsdom`
  `25.0.1` → `29.1.1` (`parse5` `7.3.0` → `8.1.1`, fixes `GHSA-wp8c-jm64-5g84`),
  bringing full `npm audit` to **0 vulnerabilities** (`35/35` Vitest files,
  `184/184` tests green).
- **Branch protection (`WP05-13`):** promoted `Analyze (java-kotlin)`,
  `Deep Agents SDK Optional Integration (No Network Calls)`, and
  `Research Worker Image Build (No Model Calls)` to `master` required status
  checks (**13 → 16** required checks, `strict: true`).

## v3.4.4 — released (2026-12-28, tag `v3.4.4` → `df87f31`, PR #284)

Published GitHub Release:
[`v3.4.4`](https://github.com/Xander-Xai/Gaobao-Advisor/releases/tag/v3.4.4)
(`ghcr.io/xander-xai/gaobao-advisor@sha256:17a99d0d6d1f65706eb76b40cf02ff049281420ef8c3bf86f92add597ac2af7d`,
Cosign keyless OIDC signature, CycloneDX SBOM asset
`sbom-df87f31622364315ed85f5a00508a8ab4e4f7475.json`). Includes merged PRs
`#275`–`#283` and the 18-dimension engineering closeout PR `#284`
(`df87f31`). Production remains **HOLD** (`#104/#147/#204/#216/#219/#220` OPEN).

### Engineering closeout (2026-12-28, merged via PR #284)

- Security (P0): escaped untrusted student fields in `server/report/cover.py`,
  added restrictive CSP + `nosniff` on `/api/v1/report/*`, blocked CSP nonce
  stamping on report/explicit-CSP responses, and preserved multi-value headers
  (`#01`, `a24e37f`).
- Resource cleanup: closed per-call OpenAI clients (`memory_manager.py`,
  `voice.py`) and Redis queues/clients across `industrial_runtime.py`,
  `admin/service.py`, `admin/limits.py`, `llm_governor.py`, `rag_cache.py`,
  `admin/worker.py` (`#02`, `#04`).
- Architecture & SQL: inverted `quality/judge/judge_router.py` → `server.*` via
  DI while keeping `F06` judge governance (`#03`); eliminated N+1 lazy loads,
  nested dual sessions and 4× rank recomputation in `data_catalog.py` and
  `legacy/gaokao_data.py` (`#05`).
- Frontend UX: scene forwarding, `<RouterLink>`, profile/report entry,
  backend-matched `model_id` regex, `VoiceModal` close/Escape/`wss:`/close-code
  feedback, responsive `ChatView` sidebars, `admin.ts` 401 notice retention,
  HTTP error `detail` propagation, and `degraded.message` / `RAG_DISABLED` /
  `RAG_ERROR` badges (`#06`, `#07`).
- Supply chain, observability, deploy & docs: SHA-pinned all 11 `uses:` in
  `release.yml` (`#09`), added stdlib JSON logging matching Promtail's schema
  with handler-close cleanup (`#10`, `a24e37f`), hardened `quick-start.sh` and
  `deploy/jdcloud/` (`#11`), and synced `FAQ-TROUBLESHOOTING.md`, `INDEX.md`,
  architecture ownership docs, `PRIVACY.md`, `PROJECT_STATUS.md` and
  `README.md` (`#12`, `#08`).

### Merged on `master` after `v3.4.3` (`5828036`..`5d52525`)

- Legacy & frontend maintenance (`#280`–`#283`): removed unshipped legacy
  Streamlit dashboard/`pillow` lockfile (`D-1` Option B, `#281`) and dead
  `legacy/agent.py` with live slot test migration (`#283`); bumped `vite`
  8.3.6→8.4.4 (`#280`) and `semver` 7.8.4→7.8.6 (`#282`).
- Dependency security (`#278`, `#279`): replaced `orjson` with `meteorjson` via
  `langsmith==0.16.12` / `langgraph-sdk==0.4.17` in both runtime and research
  worker locks; raised minimum supported Python to `3.11`.
- V4 (`#275`) & V4.1 (`#276`): SSE heartbeat/disconnect/bound, embedding
  fallback attribution & re-embed CLI, voice first-frame auth, Redis client
  close (`T-20-A`), atomic publish-count arbitration (`T-20-D`), real-MySQL
  vault cascade & prune CLI (`T-12`/`T-19`).

### V5.1 closeout (`#277`, merged as `b8a0792`)

- LLM resource governance: chat rewrite, memory summarizer, embeddings and voice
  now pass the shared `model_call`/`amodel_call` governor and task budget;
  quota/budget rejection skips the provider call (F06).
- Industrial fail-closed: the industrial profile now requires the LLM governor
  enabled with a Redis/fail-closed backend; startup validates it and the compose
  file sets it explicitly (F19).
- Privacy: RAG-cache DEBUG logs no longer include raw user query prefixes (F23).
- Session tokens: new `v1.<exp>.<hmac>` tokens carry an explicit expiry; the
  legacy deterministic token is denied by default and only accepted inside an
  explicit migration window bounded by a valid future cutoff epoch.
  Per-session revocation remains an Owner decision (F09, bounded).
- CI evidence: the 5 previously-unselected Python MySQL tests are added to the
  integration job; coverage XML/HTML are emitted and uploaded (F07/F08).
- Docs: README/status/quick-start/topology/legacy responsibility corrected (F01,
  F02, F12, F13, F15, F17, F18).

No production accuracy, independent blind test, provider invoice reconciliation
or UAT is claimed by this candidate.

## v3.4.3 — engineering closeout and public sanitization (2026-12-10)

Patch release from `master` `4af4ad4` (PR #273). Synthetic/demo source release;
production remains **HOLD**. This release publishes the closeout fixes already
merged on `master`; it does not include the later V4 (#275 `b5e4519`) / V4.1
(#276 `d55f745`) work, which was merged after this release.

- T-12: `DELETE /api/v1/memory/vault` cascades semantic rows before deleting the
  vault, so erasure is complete and foreign-key safe.
- T-15: the owner-authenticated report cover is fetched as a bearer-authenticated
  blob instead of an `<img src>`, so the owner sees it without a token in the URL.
- T-16: voice remains closed by default (`VOICE_ENABLED=false`).
- R03: admin import publish request ids persist per batch and are cleared on
  login/logout, so a lost-response retry replays the same id.
- Public tree sanitized: private career material removed from the default tree
  and private absolute paths scrubbed. This is not a history rewrite; older
  commits, tags and releases retain historical exposure.

No production accuracy, independent blind test, provider invoice reconciliation
or UAT is claimed by this release.

## Unreleased — life-cycle convergence and repository slimming (2026-12-08)

Documentation and maintenance only; no runtime, API, schema, evaluation or
release artifact changed. Production remains **HOLD**.

- Re-triaged the six external-acceptance Issues (#104, #147, #204, #216, #219,
  #220) at subtask granularity: internal engineering gaps are `VERIFIED` /
  `IMPLEMENTED_NOT_VERIFIED`, and only genuinely external conditions
  (authorized data, provider contract, independent UAT, managed-Redis HA/SLO)
  stay `BLOCKED_EXTERNAL` with the Issues **OPEN**.
- Removed the superseded `FINAL-GOVERNANCE-REPORT.md` pre-v3.3.0 snapshot from
  the tracked tree. Its text is preserved in Git history at the prior SHAs and
  is not unique evaluation evidence; the current authorities are this
  `CHANGELOG`, `docs/PROJECT_STATUS.md` and `docs/evaluation/INDEX.md`.
- Added an explicit documentation-ownership and anti-bloat policy to
  `CONTRIBUTING.md` so future rounds update existing entries instead of adding
  parallel reports.

## v3.4.2 — runtime pip removal to clear the image scan (2026-12-08)

After the OS/tooling upgrades in v3.4.1, the image scan reported one remaining HIGH
finding: a CVE attributed to the **vendored** `setuptools 70.3.0` metadata inside
pip (`pip/_vendor/vendor.txt`), while the actual installed setuptools is 84.2.1.
Rather than suppress the scan, this patch removes pip from the runtime image
(it is not needed to run the service), eliminating the unused vendored copy.
No application behavior change. The published release is **v3.4.2**.

## v3.4.1 — base-image CVE remediation for the v3.4.0 release (2026-12-08)

The `v3.4.0` tag's dry-run image scan was blocked by HIGH CVEs in the Debian base
image (`openssl` / `libssl3t64` / `libzstd1`) and in the image's bundled Python
packaging tooling (`wheel`, `jaraco.context`). This patch applies the published
OS security upgrades (`apt-get upgrade`) and upgrades the packaging toolchain in
the image; application dependencies still come strictly from `requirements.lock`.
No application behavior change. The `v3.4.1` tag exists, but no GitHub Release
was published for it (the release workflow failed); the shipped release after
this point is v3.4.2. The un-released `v3.4.0` tag is not moved.

## v3.4.0 — G04.5 owner review, release and governance closeout (2026-12-08)

Owner-authorized release of the engineering capabilities merged in #260–#263, plus
the G04.5 human-review registration. Production remains **HOLD**; all evaluation is
on synthetic/demo data.

- **Owner human review recorded.** Xander (PROJECT_OWNER) reviewed and approved the
  six synthetic policy-question items, accepted the 30-case set as a synthetic
  **development** holdout, approved the evidence-constrained synonym scoring scheme
  (synced to HARD-POL-07), and accepted the HOLD-MT-17 deterministic recomputation
  evidence while retaining its historical non-pass. Recorded as `human.review=true`,
  `review_method=OWNER_ATTESTATION`, `review_date=2026-12-08`, `independence=false`
  in `CHAT_HOLDOUT_20261208_REVIEW_ATTESTATION.json`, the policy synonym overlay and
  the rejudge receipt. This is owner-attested, **not** an independent blind review.
- **F-027A scorer hardening.** Required policy conclusions now accept the canonical
  term, a full evidence-anchored equivalent, or a trigger+conclusion group; a bare
  trigger (e.g. `一旦投档` without `不再检索`) is rejected. Wrong-conclusion/negation
  checks are unchanged. New positive/negative offline probes added.
- **F-027B accepted limitation.** Deterministic SQL recomputation enumerates the five
  eligible synthetic schools; the historical model non-pass is retained (not rewritten
  as passing). No new model tuning or full re-run.
- **Engineering content since v3.3.0** (details in the G04.1–G04.4 sections below):
  MySQL backup/restore, monitoring and OpenAPI contract; readiness-probe blocking and
  recovery fix; Java publish idempotency and terminal batch rejection; Evidence Gate /
  scorer false-kill fix; hard-case diagnostics and evidence governance; Java↔Python
  cross-language read verification; public docs and evidence convergence.
- **Release hygiene.** Version bumped to `3.4.0`. Release workflow fixed to use a
  lowercase GHCR path, scan the exact locally-built image, publish that same image
  (no post-scan rebuild), attach a CycloneDX SBOM, and sign with Cosign. No SLSA
  provenance attestation is generated or claimed.
- **Known limitations.** SYNTHETIC_DEMO only; not real-admissions accuracy; not an
  independent third-party blind test; MT-17 historical non-pass retained; external
  production acceptance (real data, UAT, HA, SLO, provider quota) not completed.

## G04.4 — public docs/evidence convergence (merged #263; included in v3.4.0; 2026-12-08)

Documentation, evidence and evaluator-harness governance only; no product
behavior change; synthetic evaluation only, production remains **HOLD**; no
release.

- **ADV-POL-16 corrected across docs.** The adversarial "wrong-conclusion leak"
  narrative is replaced by the true one: a **semantically correct draft was
  false-killed** by a missing `不意味着` negation in the Gate and scorer;
  fixed and regression-tested. Replay: `artifacts/g04_3_20261207/adv_pol_16_replay.json`.
- **Evidence Gate metrics separated.** 16 real-model candidates (16/16
  fact-correct; false-kill 0/16; wrong-pass N/A; rescue N/A) and 32 deterministic
  probes (0/17, 0/15) are reported independently; the 16 candidates did not
  validate error-blocking.
- **F-027A (HOLD-POL-07).** Evaluator gains an evidence-anchored
  `must_include_synonyms` capability with a separate overlay
  (`benchmarks/b_lite_20261206/datasets/policy_synonym_overlay_g04_4.json`) and
  an offline re-judge (`artifacts/g04_4_20261208/policy_synonym_rejudge_g04_4.json`,
  `PENDING_OWNER_REVIEW`). `must_include_terms` and `must_exclude_terms` are
  preserved; the historical 23/30 is not overwritten.
- **F-027B (HOLD-MT-17).** No deterministic business defect; the deterministic
  path enumerates eligible schools with an uncertainty note. Historical non-pass
  retained; Owner acceptance/deferral pending.
- **Multi-turn harness replay hardened.** Replay failures are no longer silently
  swallowed; a post-replay 401/empty target is attributed to
  `harness_replay_error`, and replay diagnostics are persisted per case.
- **`deterministic_completion_path` added** to disambiguate a misleading
  `deterministic_path=0` (deterministic completions labelled `DETERMINISTIC_ONLY`).
- **Docs restructured** (`README`, `PROJECT_STATUS`, `evaluation/INDEX`,
  architecture/business docs) around single entry points; the 30-case holdout is
  labelled a synthetic development diagnostic (23/30), not accuracy, with
  independent human review pending.

## Unreleased — final hard-case calibration (2026-12-07)

Final clean SHA `d0528b8` (`git_dirty=false`); synthetic engineering evidence
only, production remains **HOLD**.

- **Enumeration completeness.** `query_eligible_schools` now returns every
  school whose lowest observed score is reachable for the exact
  province/subject/year scope. The old `稳` rank band returned only the narrow
  core and made "能上哪些大学" answers incomplete.
- **Year/entity boundaries.** Unsupported years, multi-year comparison and
  non-existent schools now return an explicit scoped refusal instead of asking
  for an unrelated profile slot. The data query is year-aware, so a 2024 request
  that exists in the dataset is answered from 2024, not refused.
- **Evidence Gate association + conclusion checks.** Clause-level binding for
  school-score, province, subject and major claims; an evidence-anchored
  conclusion-contradiction check rejects an asserted inverted conclusion. Generic
  score prose is not treated as a school-bound claim. Offline probes grew from
  15 to **29** (6 association, 8 conclusion) with 0 false-kill / 0 false-accept
  (`artifacts/remediation_20261207/evidence_gate_probes.json`); G04.4 later
  extended them to **32**.
- **Default product config:** 22/22 strict success (12 deterministic, 6 LLM
  path, 6/6 first-pass, 0 degraded, 30 calls, 93.9 s, 0 errors).
- **Model-path ablation:** 22/22, 16/18 first-pass, 2 degraded but completed,
  90 calls, 298.9 s. Earlier repeats were 21/22 with 13/18 and 15/18 first-pass;
  model variability is reported (pre-final repeat raw files are not retained for
  the tracked-size budget).
- **Evidence Gate A/B/C:** clean run 18/18 all arms, 0 leak, 0 false-kill on
  clean `d0528b8`; no wrong candidate, so wrong-pass is N/A (0/0), not exercised.
  **G04.4 errata:** the former statement that the pre-final run "caught a real
  wrong conclusion (`ADV-POL-16`)" is **falsified by replay** — the draft
  ("平行不意味着填报顺序不重要") was correct and was **false-killed** by a
  negation lexicon missing `不意味着`. Corrected: 0 wrong conclusions, 1/17
  correct false-kill, wrong-pass N/A. That run belongs to historical dirty-tree
  base `9941b73` (tree `8c406c6`, `git_dirty=true`), not clean `d0528b8`.
- **Evaluation candidate metrics (whole-group, same frozen 22-case set):**
  hard-set strict pass **12/22 = 54.5% → 22/22 = 100%**; model calls
  **90 → 30 (-66.7%)**; whole-group eval wall **298.9 s → 93.9 s (-68.6%)**.
  Limits: synthetic data, frozen regression set (`independence=false`), single
  run with model variability; not production accuracy.
- **DYN-05 root cause corrected.** The 2026-12-06 failure was an unretried
  `OpenAIConnectionError`, not sparse data. The clean rerun satisfies 6/6
  (3 complete, 2 `partial_missing_year`, 1 expected refusal, 0 failed, 0
  transport, 36 calls, 164,052/7,097 tokens, 141.8 s, 5 sandbox).
- **Fixed workflow vs dynamic Agent (unit boundary):** the paired 2026-12-06
  receipt is per-task mean A `0.0159 s/task` (0 calls) vs B `29.36 s/task`
  (30 calls). The separate clean rerun is a 6-scope whole-group `141.8 s` total
  (36 calls, ≈23.6 s/task mean); do not subtract `0.0159 s` from `141.8 s`.
  No accuracy or contract advantage on the structured scope; dynamic value is
  sandbox execution and coverage/failure-contract handling.
- **CI regression wiring.** The benchmark metric/scorer/research-call tests and
  the offline gate probes are now executed by the existing CI `test` job. Full
  local regression: **2251 passed, 56 skipped, 3 xfailed**.
- **Execution credential limit.** The container chat key returned HTTP 402
  `insufficient_balance`; the final Chat runs used the separately configured
  MiniMax-M3.1-Flash key (same model/endpoint family). Provider billing remains
  NOT_MEASURED.
- Write-up: `docs/evaluation/final-hard-case-20261207.md`.

## Historical — evaluation & security remediation (2026-12-06)

The 2026-12-06 composition "4 complete + 2 sparse + 1 no-data" and the
DYN-05 "sparse-data" label are superseded: the scope set is 3 complete +
2 `partial_missing_year` + 1 `no_data`, and DYN-05 was a transport-retry failure.


Post-v3.3.0 remediation of root causes found by the panoramic audit. Synthetic
engineering evidence only; production remains **HOLD**.

- **Chat metric contract.** Added `benchmarks/b_lite_20261206/metrics_contract.py`
  with mutually exclusive outcome classes and explicit numerator/denominator/
  condition per metric. The model first-pass rate now uses the LLM candidate
  path as its denominator (11/12), not N=32. The raw receipt is unchanged;
  metrics are recomputed to `metrics_recomputed_232231Z.json`. `eval_chat.py`
  no longer reports the over-N first-pass rate and embeds `metrics_v1`.
- **Research model-call accounting.** Root cause of "249 vs 77" was a request
  log reused across runs (90+82+77) plus post-hoc journal attribution. The
  harness now counts one `end`/`error` row per logical call in a fresh per-run
  log, asserts the log reset, and reports attributed vs unattributed calls. The
  historical 77 is retired as a measurement claim. Validated on a live 1-task
  run (7 calls, 7 attributed).
- **Prompt-injection normalization.** Detection now runs on an NFKC-normalized,
  format-control-stripped detection copy (business input untouched) plus
  compact-marker matching. Fixes 2 real bypasses (fullwidth, spaced-letter) with
  0 false positives on the benign corpus (`tests/test_prompt_injection_adversarial.py`).
- **Java test accounting.** Corrected the unit count to 77 (69 catalog + 8
  gateway, `mvn test`) and wired the 16 real-MySQL IT into CI
  (`java-mysql-integration`: MySQL 8.4 service + Alembic pre-migration, fails
  closed if DB absent).
- **Evidence-gate calibration.** Offline labelled probes
  (`benchmarks/evidence_gate_probes.py`) show 0 false-kill / 0 false-accept
  across numeric-containment, 4-gram grounding and hard-flag gates. These are
  offline probes only; the business experiment below is the primary evidence.
- **Evaluator correctness.** `metrics_contract.py` now uses explicit route
  allow-lists (no `bool(route) and route != "CLARIFY"`, no `any(dims.values())`),
  raises on duplicate/foreign case ids, surfaces missing cases instead of
  shrinking N, and separates delivered-model-path rate from a provable
  `rewrite_attempts == 0` strict first-pass rate. Research call attribution
  assigns each `end`/`error` row to exactly one task and surfaces overlapping
  windows instead of double-counting.
- **Hard set + Evidence Gate A/B/C.** Frozen 22-case hard dataset
  (`chat_hard_cases_20261206.json`, AI-assisted objective Gold,
  `independence=false`). On the same real model candidates: raw draft leaked
  1/17 wrong facts, gate and gate+fallback leaked 0/17, wrong answers passed
  0/1, correct answers falsely killed 0/16, fallback rescued 1/1; reproduced on
  three post-fix runs. The pre-fix run (`hardgate2`, wrong-pass 1.0) is retained.
  Root-cause fixes: negation-aware conclusions, relative-delta exclusion,
  student-score exclusion from school grounding, and a `YEAR_SCOPE_MISMATCH` gate.
  Final calibration receipts were produced on clean SHA `0f335f8`
  (`git_dirty=false`); the later docs/artifact commit does not change eval code.
- **Dynamic research boundary.** 6 new scopes through the real Deep Agents +
  Sandbox + Oracle path: the fixed workflow satisfied the contract 6/6; Deep
  Agents satisfied 5/6 (the 2021–2025 sparse `DYN-05` failed
  `unverified_research`). Fact hash matched 4/4 where both produced facts; the
  fixed workflow used 0 calls / 0.016s vs Deep Agents 30 calls / 135,549 tokens /
  29.36s (repeat: B 6/6, 35 calls / 31.35s). Recorded as a
  **limited/negative** result: no accuracy or contract advantage, plus observed
  run-to-run instability, on the approved structured research scope; dynamic
  value is sandbox execution and coverage/failure contract handling.
- **Engineering subtraction.** Removed confirmed-dead code/docs with zero
  runtime references: `server/quality/feedback/rewriter.py`,
  `server/services/llm_router.py` (+ dedicated test), `scripts/update_data.py`
  (broken import), obsolete quotation/RAG seed scripts, `docs/web-deployment-guide.md`,
  `docs/og-image-spec.md`, and stale `tasks/` drafts. Added a read-only
  worktree/local-evidence disposition ledger
  (`docs/validation/local-worktree-disposition-20261206.md`); no worktree with
  unique content was deleted.
- **Docs.** Unified the metrics source of truth, added
  `docs/evaluation/INDEX.md` current/historical receipts, and added
  `docs/evaluation/hard-case-and-dynamic-20261206.md`.

## v3.3.0 — B-Lite + Java governance (2026-12-06)

Engineering release on synthetic data; production remains **HOLD**. No new
model capability, no RAG-gold expansion, no Memory/Skills/Context re-tuning.

Final acceptance round (R01–R16) added:

- **Strict Chat oracle + versioned receipts.** Deterministic multi-dimension
  scoring (numeric grounding, eligible/forbidden schools, province/subject
  consistency, citation, substantive policy answer, clarification slots,
  boundary safety), 17 positive/negative probes, and `b-lite-chat-eval/v2`
  receipts with git/dataset/oracle/model provenance. Explicit receipt pairing
  replaces mtime selection.
- **Deterministic-first structured queries.** Complete structured queries skip
  the model call; complex/natural-language input still uses the model.
- **Evidence-gate precision.** Fixed generic “…专业” prose being treated as a
  fabricated major (it had rejected all 6 SQL drafts and 5 policy drafts).
- **Real Deep Agents research evidence.** 12 formal synthetic tasks through the
  product endpoints → supervisor → Deep Agents → fixed SQL → Docker sandbox →
  host oracle: 10 complete, 1 partial, 1 expected refusal, 0 system/transport
  failures; paired workflow arm matched fact-for-fact at zero model cost.
- **Java write-domain hardening.** Fail-closed reader/writer separation,
  least-privilege writer provisioning, avg/order/scale validation, actor-scoped
  idempotency, publish preconditions, 4xx mapping, rejected_by/at.
- **Admin write chain.** Gateway routes the Java import API correctly; Vue
  workbench gains a 招生写入 panel; CI compose smoke covers Nginx → Gateway →
  Java → MySQL create/validate/approve/publish with invisible-until-publish.
- **Migrations.** Object-granular 0012, strict 0013 unique-expression index,
  read-only duplicate audit tool; verified on isolated MySQL 8.4.
- **Reliability.** Redis cache no longer blocks import; async usage settles
  after the stream.
- **Owner-attested Gold record.** `GOLD_REVIEW_ATTESTATION.json` records Xander's
  review of the frozen 32-case dataset (owner-attested, not independent blind).

- **CLARIFY now fires on the formal chat path.** `classify_request` is called
  with real profile completeness after `profile_check`; gaokao fact-critical
  slots are `province/score_rank/subject` (interest no longer blocks a fact
  query); policy/knowledge questions are not forced into clarification. README
  updated.
- **Evidence Gate over-kill fixed.** `source_attribution` exempts numbers bound
  to `data_query_results`/slots/RAG while still flagging invented numbers; the
  judge uses SQL rows/structured card/slots as evidence; entity regexes require
  real school/major shapes. False `UNATTRIBUTED_NUMBER`/`JUDGE_REJECTED`
  degradations reduced.
- **Routing fixes.** `REFUSE` now applies only to policy/knowledge questions
  without RAG evidence (not to SQL fact queries); common knowledge phrasings
  route to the corpus instead of CLARIFY.
- **Research reliability.** Bounded retry for connection/timeout/504,
  wall-clock cap, Deep Agents provider path now retries through the governor,
  and interrupted TaskRuns finish `FAILED` (lease released) instead of
  `RUNNING`.
- **Java admissions write domain.** Import -> validation -> review -> atomic
  publish into `admission_scores`, with idempotency, optimistic concurrency,
  server-side role auth, audit, and real-MySQL integration tests (see
  `docs/business/admissions-import-governance.md`).
- **Architecture.** Deterministic answer gates extracted to
  `server/routes/answer_gate.py`; formal-vs-labs boundary enforced by
  `tests/test_formal_labs_boundary.py`; experiment API remains operator-gated.
- **CodeQL #33 hardened.** Atomic 0600-from-creation credentials write; FP
  assessment in `docs/security/codeql-33-assessment.md`.
- **Evaluation.** Real `MiniMax-M3.1-Flash` chat eval (N=32, synthetic,
  owner-attested gold): 32/32 system delivery; model first-pass **11/12 on the
  LLM path** (9 deterministic SQL, 1 deterministic fallback, 1/32 degraded), as
  recomputed in `metrics_recomputed_232231Z.json`. (An earlier snapshot in this
  round reported 16/32 first-pass/16 degraded from a different ablation; the
  current authoritative receipt is `chat_eval_20261205T232231Z-final.json`, see
  `docs/evaluation/INDEX.md`.) Deterministic workflow vs model graph paired
  comparison (12 structured tasks): 12/12 @0.11s/0 model calls vs 12/12 final
  (4/12 first-pass) @24.6s.

## 3.2.2 — Closeout patch (2026-12-05)

Engineering-only patch on synthetic data; production remains **HOLD** and no
`PRODUCTION_VALIDATED` or business-accuracy claim is made.

- **Quality Worker idle false-fault fixed.** `RedisQueue` now sizes the Redis
  client `socket_timeout` strictly above the `BRPOP` blocking window (floor 5s,
  +2s margin) instead of both being 2s. An idle queue returns `None`; genuine
  read timeouts and transport failures still raise `QueueUnavailable`. A
  deterministic unit test plus a real-Redis idle regression were added; a
  10-minute continuous idle run (602s, 299 blocking reads) recorded 0 faults.
- **CodeQL #30 (clear-text logging of the generated admin password) fixed.**
  `scripts/setup_full_env.py` now requires the operator to supply the admin
  password (`--admin-password` / `GAOBAO_ADMIN_PASSWORD`) and stores only its
  PBKDF2 hash; the plaintext is never written to disk, stdout, stderr or CI
  logs. A regression test asserts the plaintext is absent from stdout/stderr and
  from `.env.full`, and that the stored hash verifies.
- **Research eval Governor metric fixed.** `benchmarks/research_redis_governor_e2e.py`
  now counts only `llm_governor_*_total` counters; the `_created` gauge is a
  Unix timestamp and must not be summed as a call count.
- **Docs/status reconciled.** Version, migration head (`20261205_0011`), Java
  `/screen`-has-no-UI boundary, single-node TaskRun lease/CAS scope, default-off
  memory and production HOLD are stated consistently. See
  `docs/validation/closeout-20261205.md` and `docs/bad-cases.md`.
- **Version** bumped to `3.2.2`; no Agent/Java/RAG/Memory functionality added.

## 3.2.1 — Shared Redis governor closeout (2026-12-05)

All items below are engineering evidence on synthetic data; production remains
**HOLD** and `PRODUCTION_VALIDATED` is not claimed.

- **Research Worker now uses the shared governor.** Added `redis>=5.0.0` to
  `requirements-research-worker.in` and `redis==8.1.0` with wheel/sdist hashes to
  the pinned worker lock; `Dockerfile.research-worker` verifies `import redis` at
  build time. API and Worker share one `REDIS_URL` and the unchanged
  `gaobao:llm:v1:<provider>:{rpm,tpm,conc}` namespace.
- **fail_closed cannot silently degrade.** Initialization now distinguishes a
  missing driver, missing/invalid URL and failed connection. When Redis is
  required or `GAOBAO_LLM_GOVERNOR_FAILURE_MODE=fail_closed`, the governor selects
  a rejecting `fail_closed` backend; runtime Redis errors are also rejected.
  Explicit dev `local_fallback` still degrades with a warning and a
  `decision=fallback` metric. Redis settlement pins the acquire window so usage
  reconciles against the same TPM key.
- **Targeted verification only.** Rebuilt worker image imports `redis 8.1.0` and
  pings the shared test Redis. Two OS processes (`api`, `worker`) on a low quota:
  20 attempts → 5 admitted / 15 rejected / 0 violations, both on RedisBackend,
  both with leases released. Fail-closed checks 5/5, settlement probe
  TPM `100 → 130`. One real formal-entry MiniMax + Deep Agents + Sandbox task
  reached `SUCCEEDED` / `VERIFIED_RESEARCH` (6 groups, report `200`, 8 calls,
  36,006 / 1,313 tokens) with 8 `admitted` decisions `detail=redis`, 0 rejected,
  0 settle errors. The 13/13 consultation run, historical LocalBackend 2/2
  research cases and 19/24 frozen suite were **not** re-run.
- **Evidence.** `docs/validation/harness-e2e-20261205.md` now separates the
  historical LocalBackend run from the latest RedisBackend run. Sanitized
  reproduction assets: `benchmarks/research_redis_governor_e2e.py`,
  `scripts/validate_governor_fail_closed.py` and the updated
  `scripts/validate_llm_governor_two_process.py`. No keys, private data or
  sensitive logs are committed. Production remains **HOLD**.

## 3.2.0 — B+ governance round (2026-12-05)

All items below are engineering evidence on synthetic data; production remains
**HOLD** and `PRODUCTION_VALIDATED` is not claimed.

- **Final targeted harness acceptance (2026-12-05, evidence only, no code
  change).** The formal-entry managed research execution path was exercised with
  the real MiniMax-M3.1-Flash model and a rebuilt, digest-pinned Docker sandbox:
  low-risk auto-approval and independent human approval each reached
  `SUCCEEDED` / `VERIFIED_RESEARCH`, a partial-data scope reached `NEEDS_REVIEW`
  with an explicit coverage gap, and a no-history scope was refused with 0 model
  calls. Complete research 2/2, partial 1/1, refusal 1/1 — separate from the
  13/13 ordinary-consultation result and the historical 19/24 direct-engine
  suite. All 23 model calls were governor-admitted with 0 rejections and 0 quota
  violations; 14/14 targeted constraint tests passed. No product code, security
  gate, Oracle standard or approval requirement was changed. Details:
  `docs/validation/harness-e2e-20261205.md`.

- **Routing/prompt correctness.** The seven-path classifier now drives an
  observable routing outcome (state/trace, `chat_route_total`, final SSE event)
  with `DYNAMIC_RESEARCH` dispatch and evidence-gated `REFUSE`; the duplicate
  research regex was collapsed onto `research_routing`. A versioned repo-root
  `system_prompt.md` is now actually loaded (was silently a one-line fallback).
- **Shared LLM governor.** `server/services/llm_governor.py` admits every real
  provider attempt through one Redis Lua script (RPM/TPM/concurrency, TTL
  leases) with a task budget (`server/agent/task_budget.py`). Chat, judge and
  Deep Agents calls are wrapped; retries are fresh admissions and the sync SDK
  no longer compounds retries. Two OS processes share a test quota exactly
  (5 admitted / 15 rejected / 0 violations).
- **Opt-in semantic memory.** New `semantic_memory_entries` table + migration,
  write screening, dedupe/TTL/delete, embedding retrieval and bounded inert
  prompt injection, sharing the existing user-memory vault identity. A real
  MiniMax A/B/C study showed **no stable incremental benefit** while adding
  ~37% input tokens, so it stays **default OFF**.
- **Java business depth.** Read-only `GET /api/v1/catalog/screen` adds
  multi-condition screening with cursor pagination, missing-rank accounting and
  provenance; Java catalog tests 27/27 and a real MySQL smoke call returned
  `total=3048` with `provenance 1.1.0`. Python adapter + Vue client wired.
- **Formal harness acceptance.** `benchmarks/harness_e2e_acceptance.py` exercises
  the real `/api/v1/chat` entry with MiniMax-M3.1-Flash: **13/13** business
  outcomes; an unreachable-provider run degrades **13/13** deterministically
  with failures retained. A MiniMax hidden-reasoning empty-draft defect was
  fixed via `reasoning_effort`.
- **Regression.** Full Python suite: 2152 passed, 48 skipped, 3 xfailed.

## Unreleased

Research-default governance (2026-12-04, branch
`governance/research-default-20261204`; **merged as PR #250 / squash `1aa7b17`;
not released as a tag**):

- The Chat complex-research capability is now **default-on when configured**.
  `ADMISSIONS_RESEARCH_ENABLED` and `ADMISSIONS_RESEARCH_USER_REQUESTS_ENABLED`
  default to `true`; `ADMISSIONS_RESEARCH_EMERGENCY_STOP` defaults to `false`
  and stops new requests and execution when enabled. Missing configuration is
  reported as explicit reasons instead of a fabricated research result. The
  industrial profile still requires `ADMISSIONS_RESEARCH_ENABLED=false` at
  startup.
- Added an explicit seven-path request classifier
  (`SQL_FACT` / `POLICY_RAG` / `PERSONALIZED_GRAPH` / `DETERMINISTIC_STAT` /
  `DYNAMIC_RESEARCH` / `CLARIFY` / `REFUSE`). Only `DYNAMIC_RESEARCH` changes
  dispatch (to the approval form); the other six are the turn's labelled,
  observable routing outcome and do **not** each start a separate workflow. A
  confirmed policy question without retrieved evidence resolves to `REFUSE` and
  is enforced by the deterministic evidence gate, never promoted to dynamic
  research. Public chat records the effective path in state/trace, a metric and
  the final SSE event.
- Added deterministic server-side low-risk auto-authorization with a
  same-transaction `research_authorization_audit` journal
  (`AUTO_AUTHORIZED`, `approved_by == "auto_policy:v1"`); higher-risk scopes
  remain `PENDING_APPROVAL` for independent human maker-checker approval. No
  LLM grants permission.
- Added a bounded in-process supervisor that consumes only approved TaskRuns
  through the existing `execute_approved` path, gated by
  `ADMISSIONS_RESEARCH_WORKER_ENABLED` and full execution readiness including
  model credentials; lease, fencing, timeout, expiry and container cleanup are
  unchanged. Operator CLI and dispatcher remain available for controlled runs.
- Added the authorization-audit read endpoint; capability state is available via
  `/options.capability`, SSE and the verified `/capability` endpoint. Aggregate
  reports now state `数据来源: 已授权数据集 <dataset_ref>`. Documented the Web
  entry, switches, prerequisites and honest evidence boundary.
- Deterministic contract tests pass in the local worktree (26 tests across
  `tests/test_research_default_governance.py` and
  `tests/test_chat_research_runs.py`). Real-model/real-data acceptance was NOT
  re-run: this environment has no research model key, pinned sandbox image or
  authorized real admissions data (`BLOCKED`).

**Production HOLD unchanged.** No authorized real admissions dataset, no
independently verified production UAT, and no provider billing reconciliation
is claimed; prior real-provider runs used synthetic data and are engineering
evidence only. Long-term user memory remains default-off and
production-forbidden.

## 3.1.5 — 2026-12-03 (released)

This candidate continues the v3.1.4 synthetic/demo baseline. Production remains
**HOLD**; provider billing, independent gold and production UAT are not claimed.

- **MiniMax research governance.** The default research preset is
  `minimax-m3-flash` / `MiniMax-M3.1-Flash`; research credentials, endpoint and
  model are resolved as one provider group. Managed approvals freeze a versioned,
  non-secret provider/endpoint identity and reject legacy or mismatched approvals
  before claim. Research clients disable redirects and use the approved
  configuration snapshot.
- **Reproducible worker.** Added an isolated Python 3.11
  `Dockerfile.research-worker` with a pinned, hash-checked
  `requirements-research-worker.lock` (`deepagents 0.7.44`), separate from the
  API lock.
- **Harness reliability.** Complete receipts can be finalized deterministically
  by the Host when the SQL/sandbox prerequisites hold; repeated deterministic
  delegation is idempotent. Planner action JSON has a bounded 768-token budget.
  Optional metadata-only `GAOBAO_LLM_REQUEST_LOG` records model/usage/latency
  without prompts or credentials.
- **Java/Python integration.** The research history dimension can read the
  Java Catalog admissions API through a bounded, fail-closed adapter that must
  match authoritative SQL row-for-row. Maven verify, Java/MySQL/Redis Compose,
  outage recovery, shared Redis limiting and Vue typecheck/tests/build passed.
- **Evaluation.** Managed `MiniMax-M3.1-Flash` sandbox research reached
  `VERIFIED_RESEARCH`. A frozen direct-engine suite recorded 19/24 complete
  (19/19 provider-reachable), 6/6 partial and 6/6 no-history refusals; five
  provider transport failures remain in the denominator with unknown usage.
  Context input tokens fell 7.87% at equal pooled quality; staged Skills improved
  7/8 to 8/8 at 4.8× prompt tokens. Oracle directed probe: 32/32 invalid
  rejected and 12/12 valid accepted after `6ddfd9d`.
- Evidence: [`docs/validation/minimax-final-acceptance-20261203.md`](docs/validation/minimax-final-acceptance-20261203.md).

## 3.1.4 — 2026-12-02 (released)

Final engineering freeze after the evidence and Issue audit. This is still a
synthetic/demo source release; production acceptance remains **HOLD**. The
release PR was prepared while GitHub Actions was in a major outage, so merge and
tagging wait for the required exact-head checks.

- **Catalog.** Added a bounded read-only
  `GET /api/v1/catalog/rank-comparison` for the same province / subject / batch
  across at most 10 years, with required scope, cursor pagination, `school_ids`
  bound and a separate `missing_rank_count` for rows without `min_rank`. It is
  explicitly `DESCRIPTIVE_ONLY_SAME_PROVINCE_SUBJECT_BATCH`, not a trend or
  admission prediction. Squash-merged from PR #245.
- **Scripts.** Removed the duplicate `check_db_real.py`; `check_db_stats.py` is
  the single entry point and accepts `--db`, `--data-dir`, `--year`.
- **Evaluation evidence.** Reran the full frozen 39-case real-provider suite on
  the final candidate Python path: **39/39** deterministic content/citation
  checks, 0 critical failures, p50 33.4 s / p95 50.0 s / max 114.1 s, 30/39
  degraded and 31/39 review-required. A new private receipt was retained. This
  replaces the earlier unretained latency figures.
- **Governance.** Corrected stale Issue/document references and removed
  working-session wording from public documentation. External gates
  (authorized data/gold, provider billing, real Context/UAT, distributed
  governor/rate-limit capacity, memory identity/backup) remain open and are not
  claimed as production validation.

## 3.1.3 — 2026-12-02

Focused capability-gap governance for #204, #216 and #219. This patch does not
change the production verdict (**HOLD**) and does not merge the archived #217 or
#218 branches.

- **#204 real agent loop.** The bounded research sandbox now publishes its exact
  input/output contract in the skill, system prompt, tool description and task
  message, so a real model can produce the oracle-verified `{"groups": [...]}`
  shape. Sandbox exit/oracle failures are logged with bounded diagnostics, and
  container cleanup retries before failing closed instead of leaving a transient
  `Created` container behind. One representative case was exercised through the
  formal entry (`/api/v1/chat/research-runs` → independent admin approval →
  dispatch CLI → Deep Agents → Docker sandbox → persisted report readback) with
  SiliconFlow `Qwen/Qwen3-Coder-30B-A3B-Instruct`; it reached `NEEDS_REVIEW`
  with a verified aggregate report, and a different session received 404.
  Real user data rights, independent review and production deployment remain
  external.
- **#216 model resource governance.** The existing per-call reliability layer
  now honours a provider `Retry-After` (seconds or HTTP date) and compatible
  rate-limit reset hints inside an operator bound
  (`GAOBAO_LLM_MAX_RETRY_AFTER_SECONDS`, default 30 s, max 120 s), with bounded
  exponential fallback otherwise. It adds `llm_provider_429_total`,
  `llm_retry_total` and `llm_retry_after_honored_total`, and the opt-in chat
  repair call now records provider usage. No second gateway or rate limiter was
  introduced. Distributed RPM/TPM/concurrency limits and real provider-contract
  values remain with #216 because no authorized contract was available.
- **#219 memory.** No code gap was found in the current opt-in memory layer:
  classification, storage, read/update/delete, owner credentials, CAS, expiry,
  session isolation and production-off gating are covered by the existing
  targeted tests. Real identity binding, backup retention/erasure and real-model
  memory effect remain external gates in #219; personal memory stays disabled by
  default and the scope is unchanged.

## 3.1.2 — 2026-12-02

- Fixed the `JUDGE_UNAVAILABLE` root cause. Hybrid-reasoning models such as
  SiliconFlow `Qwen/Qwen3-8B` were spending hundreds of hidden reasoning tokens
  per Judge dimension and exceeding the 8 s diagnostic budget. Structured Judge
  calls now send `enable_thinking: false` for Qwen3/QwQ families by default
  (`GAOBAO_JUDGE_DISABLE_THINKING=auto`), with one fallback if a provider rejects
  the vendor field. The Judge remains diagnostic; deterministic evidence and
  safety gates are unchanged. Three representative real-model cases scored all
  dimensions in 2.8–5.4 s; the frozen 39-case suite was not re-run.
- Added provider-usage observation for the ordinary chat draft, Judge and Deep
  Agents through the existing Prometheus registry: model, provider, input/output
  tokens, cached prompt tokens, call count and latency. Cost is an optional local
  CNY estimate under an operator-supplied rate card; provider billing remains
  unreconciled.
- Clarified the evaluation record: 39/39 is a deterministic content/citation
  check on frozen owner-attested cases, not model or admissions accuracy. The
  holdout split is not an independent generalization test because
  `GAOBAO-REAL-RAG-018` directed the policy-fallback remediation.
- Closed the archived feature PRs #217 and #218 after verifying their saved
  patches reproduce the exact PR head trees. Their remaining production scope
  stays with #216 and #219, and the corresponding development branches were
  removed.

## 3.1.1 — 2026-12-02

- Policy answers now degrade to an extractive, cited answer built from the
  retrieved corpus when the model draft is empty or rejected by a deterministic
  gate, instead of returning a content-less template. The fallback quotes only
  corpus prose, drops synthetic school examples, and cannot invent scores or
  policy text.
- Empty model streams get the same bounded retry budget as retryable provider
  errors; a persistent empty draft falls back to the grounded evidence answer.
- The diagnostic judge now has a whole-round wall-clock budget
  (`GAOBAO_JUDGE_TOTAL_TIMEOUT_SECONDS`, default 8 s). Deterministic
  hallucination detection still runs on timeout, so review flags are preserved
  without letting a slow scorer dominate answer latency.
- Java Catalog adds deterministic admissions-history and major-catalogue read
  endpoints with typed DTOs, cursor pagination, validated filters and a unified
  `{code, message}` error envelope. The Vue data explorer calls the admissions
  endpoint through the existing Gateway route.
- Extended `docs/architecture/module-responsibilities-and-acceptance.md` and
  removed the unused root `agent.py`, `gaokao_data.py`, `ratelimit.py` and
  `kb_retriever.py` re-export shims; remaining scripts import
  `server.services.kb_retriever` directly.
- The archived static `h5/index.html` demo moved to `legacy/h5/`.
- Final full 39-case real-model run on the frozen cases: **39/39 (100%)**
  content/citation pass, 0 critical, 0 HTTP non-200; latency p50 30.7 s,
  p95 40.6 s, max 41.8 s. 31/39 answers are marked degraded and 35/39
  review-required, mostly because the diagnostic Judge exceeds its 8 s budget.
  Provider usage/cost remain `NOT_MEASURED`; this is not production or
  independent-gold acceptance.
- Fixed the evidence handed to the LLM-as-Judge: retrieved chunks are now
  joined into one text block, so school, major and number checks use substring
  containment instead of list-element identity. The hallucination detector
  also accepts a list defensively.
- Narrowed the hallucination detector's false positives: major-name captures
  glued to prose (`而临床医学`) and the `非官方数据 → source_missing` pattern no
  longer raise hard flags.
- Closed a retrieval coverage gap in `server/services/kb_retriever.py`: a group
  selected by a direct trigger now contributes its best matching chunk even
  when no chunk clears the per-chunk BM25 floor, so a selected group always
  has a citation. The chunk must still share a query term.
- Separated the diagnostic judge from the answer gate: a subjective judge
  `fail` / `needs_rewrite` is now a `JUDGE_LOW_QUALITY` review signal instead
  of replacing a draft that already passed the deterministic gates. Hard
  entity, contradiction, attribution and admissions-number signals still fail
  closed, and the final Evidence Gate is unchanged.
- Deterministic template answers no longer wait for the paid diagnostic judge.
- Recorded the 2026-12-01 closeout state in `docs/PROJECT_STATUS.md`: the
  35/39 full-suite result on `0cd13a06`, the 10-case policy subset 8/10 on the
  closeout head, the measured external-model latency and judge limits, the
  still-unmeasured research Harness / cost / Context A/B items, the boundary
  between local engineering delivery and production acceptance, and the final
  classification of the four deferred pull requests.

## 3.1.0 — 2026-12-02

Engineering closeout release. Synthetic/demo deployment only; production
acceptance remains HOLD.

- Fixed the flaky Docker Sandbox output-limit probe: the negative probe now
  streams while the container is alive, so the bounded host reader reliably
  raises `SandboxOutputExceeded`; added non-sensitive per-probe diagnostics.
- Extracted the security-relevant parts of PR #221: the Java Catalog token
  bucket now persists a non-regressing logical clock and returns an exact
  `(allowed, retry_after)` pair; Gateway 429s carry `Retry-After`; malformed
  decisions remain 503; the industrial Nginx edge appends `X-Forwarded-For` for
  right-to-left trusted-proxy resolution and closes the unused `/ws/` edge;
  industrial Compose requires explicit `TRUSTED_PROXIES`.
- Kept PR #215's admissions-history composite index and the Python rate-limit
  clock/`Retry-After`/trusted-proxy corrections from the earlier #231
  extraction.
- Real-model business evaluation on the frozen consultation/RAG/Judge path:
  **36/39 (92.31%)**, 0 critical failures; SQL 15/15, refusal 10/10, multi-turn
  4/4, policy RAG 7/10. The three policy failures are non-critical
  `policy_content_missing`; one passed on a single targeted retry and two
  returned empty model drafts twice. Judge timeouts flag answers for review but
  do not discard deterministic-gate-clean drafts.
- Recorded honest evidence boundaries: data rights and independent reviewer
  identity unverified, provider billing/usage not reconciled, real admissions
  quality and production UAT `NOT_MEASURED`.
- Disposed the legacy PR queue: #215 superseded by #231; #221's valuable code
  extracted via #235; #217 and #218 remain deferred to their production-gate
  Issues (#216, #219) with archived patches and branches retained.

## 3.0.0 Preview — 2026-11-26

- Isolated the standard Compose topology by project name, removed fixed
  container names, and made published HTTP ports configurable for parallel
  local validation.
- Migrated GitHub Actions from deprecated Node.js 20 action revisions to
  current Node.js 24-compatible releases pinned by full commit SHA; upgraded
  CodeQL Action to v4.
- Documented that the default `InMemorySaver` does not restore internal model
  graph state across worker processes; the durable TaskRun journal tracks
  business lifecycle, not graph checkpoints.
- Added admissions source manifests and row-level lineage checks for the
  industrial SQL consultation boundary (#203).
- Added a structured Chat entry for selected complex admissions-research
  requests, bound to the owning session and the existing private TaskRun journal
  (#205, #208).
- Added HTTP regression coverage across request creation, independent approval,
  Worker execution, private report retrieval and session isolation (#206).
- Excluded synthetic schools from the managed admissions research options and
  execution boundary (#207).
- Preserved the deterministic consultation path for simple requests and kept
  paid research execution behind explicit configuration, approval and worker
  authorization.
- Updated evidence, architecture and release documentation to distinguish
  synthetic verification from real provider, real-data and production
  acceptance.
- Documented the missing user-facing volunteer-plan audit separately from the
  synthetic decision-card regression and recorded the 2026-11-26 Harness and
  business acceptance evidence.
- Formatted offline consultation output from major and rank lookup records as
  bounded user-facing facts instead of exposing Python dictionary reprs.

## Version history

- `3.1.0` is the current application version declared in
  `server/__init__.py` and `pyproject.toml`. GitHub Release `v3.1.0` is the
  2026-12-02 engineering closeout; it distributes source only, uses synthetic
  demo data, and does not establish real admissions quality or production
  validation.
- `3.0.0` was published as a prerelease preview at
  `fbcf979ff22bc8a3746106f99f0217568ba70837` on 2026-11-26.
- Prior notable changes are preserved in Git history and dated records under
  `docs/audits/`, `docs/governance/`, `docs/validation/` and `docs/performance/`.
