# Formal request path vs. lab/evaluation assets

Gaobao keeps two kinds of code that must not be confused:

| Kind | Where | Default? | Purpose |
|---|---|---|---|
| Formal consultation | `server/routes/chat.py` + `server/graph/**` | yes | public `/api/v1/chat` SSE |
| Deterministic gate | `server/routes/answer_gate.py` | yes | numbers/entities/source/grounding |
| Formal research | `server/routes/chat_research_runs.py` -> `server/agent/research_supervisor.py` -> `admissions_research_taskrun.py` -> `admissions_deepagents.py` | opt-in, gated | authorized, sandboxed research |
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

Some formal TaskRun plumbing (`deepagents_adapter.py`, `taskrun_store.py`,
`taskrun_receipt_verifier.py`) imports the synthetic *data models* used by the
demo research flow (`synthetic_decision_card.DecisionCardProfile`, etc.). This
is a shared data-shape dependency, not a second execution path. It is recorded
here so a future refactor can move those models to a neutral `models` module
without changing behaviour. It is intentionally **not** rewritten this round to
avoid destabilising the verified research harness.
