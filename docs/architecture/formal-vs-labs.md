# Formal request path vs. lab/evaluation assets

Gaobao keeps two kinds of code that must not be confused:

| Kind | Where | Default? | Purpose |
|---|---|---|---|
| Formal consultation | `server/routes/chat.py` + `server/graph/**` | yes | public `/api/v1/chat` SSE |
| Deterministic gate | `server/routes/answer_gate.py` | yes | numbers/entities/source/grounding |
| Formal research | `server/routes/chat_research_runs.py` -> `server/agent/research_supervisor.py` -> `admissions_research_taskrun.py` -> `admissions_deepagents.py` | default-on when fully configured; prerequisite-gated; industrial profile forced off | authorized, sandboxed research |
| Lab/eval harnesses | `server/agent/synthetic_*`, `readonly_*`, `decision_card_*`, `native_taskrun_harness.py`, `benchmarks/**` | no | deterministic evaluation only |
| Experiment API | `server/routes/agent_experiments.py` | no (operator + `ENABLE_SYNTHETIC_AGENT_EXPERIMENT=true`, non-production) | synthetic demo of multi-step research |

## Invariants (enforced by `tests/test_formal_labs_boundary.py`)

1. Public route modules never import `synthetic_*` / `readonly_*` /
   `decision_card_*` / the experiment API.
2. The experiment API is namespaced under `/api/v1/admin/agent-experiments`,
   requires the `operator` role, and is feature-gated (404 otherwise).
3. `server/routes/chat.py` delegates deterministic answer gates to
   `server/routes/answer_gate.py`; the route module owns request/SSE
   orchestration, not fact rules.
4. The formal research entrypoints are the `research_supervisor` ->
   `admissions_research_taskrun` -> `admissions_deepagents` chain; lab
   harnesses are not a second default engine.

## Known, documented coupling (not a runtime leak)

- **Formal research is clean.** `research_supervisor.py`,
  `admissions_research_taskrun.py` and `admissions_deepagents.py` import no
  `synthetic_*`, `readonly_*`, `decision_card_*`, `native_taskrun_harness` or
  `scripts.seed_demo_data` assets. `tests/test_formal_labs_boundary.py` asserts
  this boundary for the public routes *and* the formal research modules.
- **Synthetic TaskRun plumbing is lab-only.** `deepagents_adapter.py`,
  `taskrun_store.py`, `taskrun_receipt_verifier.py`, `deepagents_checkpoint.py`
  and related modules import the synthetic demo data models
  (`synthetic_decision_card.DecisionCardProfile`, etc.). That is a shared
  data-shape dependency inside the synthetic evaluation harness, not a second
  formal engine. A future refactor can move those models to a neutral module;
  it is intentionally deferred so the verified formal research path is not
  destabilised. The formal research journal and the synthetic TaskRun store
  reject each other's schema by design.

## 2026-12-06 remediation decision

The panoramic audit flagged lab/formal mixing, tracked `legacy/`, and a large
test/doc surface. This round deliberately **did not** perform large physical
moves (moving `synthetic_*`/`readonly_*`/`decision_card_*` into a new package,
deleting `legacy/`, or mass-renaming docs) because the import boundary is already
enforced by `tests/test_formal_labs_boundary.py` and a bulk move would risk the
frozen v3.3.0 evidence chain for no engineering-relevant gain. Instead this round:

- consolidated evaluation provenance into `docs/evaluation/INDEX.md`
  (current vs historical receipts), and
- kept the formal-research import boundary as the enforced contract.

A future move of the synthetic data models to a neutral module remains an
explicitly deferred, non-blocking refactor.

## Unused / test-only / legacy modules (V5.1 inventory; no deletion)

The V5.0 panoramic audit flagged modules with no production caller. Per the V5.1
non-goals they are **documented, not deleted** (a bulk delete/move would risk the
frozen evidence chain for no runtime gain):

| Module | Status | Why it stays |
|---|---|---|
| `server/services/vector_index.py` | no external importer | optional dense-index helper; keep as isolated experiment until a caller/tests are added |
| `server/services/emotion.py` | tests only | chat event shape/emotion helpers are exercised by tests, not a live route |
| `server/agent/admissions_research_dispatch.py` | operator/CLI + tests | bounded dispatch path documented for authorized research hosts |
| `server/agent/native_taskrun_harness.py`, `readonly_*`, `synthetic_*` | lab/eval only | deterministic evaluation assets, not a second chat engine |

**Legacy live in the default path (explicit):** `legacy/gaokao_data.py` is not
dead. It is imported by `server/services/data_query.py` and used by the default
consultation SQL path. `DATA_YEAR` likewise flows from it. The directory name is
historical; the module carries live SQL data access. `legacy/h5/` remains
deprecated/historical; `legacy/admin.py` was removed on 2026-12-27 (D-1
Option B) and `legacy/agent.py` was removed on 2026-12-28 (Option B
dead-module removal), while `legacy/gaokao_data.py` is live. Do not treat the
`legacy/` prefix as evidence that a module is unused.

**Research recovery boundary (F26):** the Deep Agents adapter uses an in-memory
checkpoint saver; there is no cross-process distributed graph resume. The durable
research journal persists task lifecycle/approval/receipts, not model graph state.
This is an accepted limitation, not a hidden capability.
