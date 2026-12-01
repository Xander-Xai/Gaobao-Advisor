# MiniMax real-model research acceptance — 2026-12-01

Evidence class: real MiniMax pay-as-you-go provider calls against the isolated
third-party-derived evaluation database (rights unverified, no publication). The
model receives only coverage/receipt metadata, never raw admission rows. All
private receipts live outside Git. No production status is claimed.

## Provider and protocol

- Provider: MiniMax 国内站, OpenAI-compatible Chat Completions.
- Base URL: `https://api.minimax.cn/v1` (国际站为 `https://api.minimax.io/v1`，以 Key 归属为准).
- Model: `MiniMax-M3.1-Flash` (per operator instruction; `MiniMax-M3` was validated first).
- Access: independent research env (`RESEARCH_LLM_*`) mapped onto the existing
  research clients; ordinary Chat/Judge `LLM_*` and global `OPENAI_*` are not
  rewritten. Output budget 4096 (`RESEARCH_LLM_MAX_OUTPUT_TOKENS`), single-request
  timeout 120 s (`GAOBAO_PROVIDER_TIMEOUT_SECONDS`), `reasoning_effort=low`.
- Pricing snapshot (CNY, dated 2026-12-01,
  `https://platform.minimax.cn/docs/pricing/overview`): M3.1-Flash input 1.00 /
  output 4.00 / cache read 0.10 CNY per million tokens. M3 ≤512k input tokens
  (standard tier) 2.10 / 8.40 / 0.42. No currency mixing.

## Function-calling preflight (real calls)

- Raw OpenAI SDK: plain text, single tool call, `tool_call_id` round-trip,
  multi-turn tool result, final answer — PASS; `finish_reason` =
  `stop`/`tool_calls`/`stop`; usage and `prompt_tokens_details.cached_tokens`
  reported.
- ChatOpenAI/LangChain 1.3.0: multi-turn tool flow works and returns a final
  answer. `reasoning_content` can appear (875 chars on a reasoning prompt) but
  `ChatOpenAI` does not extract/preserve it (upstream documented limitation).
  Thinking is never logged or shown to users; the research clients set a bounded
  `reasoning_effort` so thinking does not consume the output budget.
- `response_format={"type":"json_object"}` is accepted by M3.1-Flash.

## Managed Agent Harness — three representative scopes

Submitted by `operator`, approved by a distinct `admin` over the real HTTP API;
journal state, approver and spec SHA persisted.

| Scope | Run | Terminal state | Engine status | Input / Output tokens | Latency |
|---|---|---|---|---|---|
| 法学 / 北京 | `research_7de962…` | NEEDS_REVIEW | VERIFIED_PARTIAL_RESEARCH | 29307 / 1467 | 67.7 s |
| 经济学 / 湖北 | `research_83d3dc…` | NEEDS_REVIEW | VERIFIED_PARTIAL_RESEARCH | 25910 / 1667 | 50.8 s |
| 行政管理 / 江苏 | `research_c2e00e…` | NEEDS_REVIEW | VERIFIED_PARTIAL_RESEARCH | 32435 / 1431 | 95.2 s |

Each successful run: real `task` subagent delegations, `analyze_history` sandbox
call with `VERIFIED_DESCRIPTIVE_ANALYSIS`, two opaque SQL receipts whose digest
the host re-computes from an independent re-read, and `admission_recommendation_verified=false`.

Flakiness retained as evidence: repeated CLI dispatcher attempts on 法学/北京
returned `FAILED/unverified_finish` (model ended one of the 8 allowed model calls
without `submit_research`). The retained success for that scope came through the
same managed `execute_approved` lifecycle function invoked directly; the other two
scopes succeeded through the official dispatch CLI. No call-count or gate limit
was raised to force success.

## Context Engineering A/B

`benchmarks/context_ab_eval.py`, same model/data, 2 trials × 2 arms × 8 frozen
cases (4 holdout), ≤64 calls and ≤100k reported tokens per arm.

- Business completion: 5/8 cases in BOTH arms (no regression).
- Holdout: no regression; every trial holds a holdout token reduction.
- `median_holdout_token_delta = -917.5` tokens (compact arm lower).
- Full arm: ~38189 prompt / ~6800 completion tokens, 41 calls, observation chars 30159→30159.
- Compact arm: ~35195 prompt / ~7000 completion tokens, 41 calls, observation chars 30159→23602.
- `statistical_significance = NOT_ESTABLISHED`; `descriptive_candidate = REVIEW_REQUIRED`;
  real-user quality `NOT_MEASURED`; independent expert gold not established.

## Cost (recorded usage; not a billing reconciliation)

- Recorded paid usage across preflight + 3 successful research runs + Context A/B:
  236,725 prompt / 32,373 completion tokens, 193 requests, 833 cache-hit tokens.
- Self-declared estimate at the 2026-12-01 CNY snapshot: **¥0.365467**.
- 3 research tasks alone: 87,652 prompt / 4,565 completion tokens ≈ **¥0.106**,
  i.e. ≈ **¥0.035 per successful task**.
- Failed/aborted attempts were not all metered; worst-case full-round estimate
  remains well under the ¥10 cap. Platform invoice was not obtained, so billing
  is **NOT_RECONCILED** and no invoice claim is made.

## Verdict

Real Harness business closure: 3/3 representative scopes reached a verified
terminal research report with independent SQL receipts and sandbox verification
(1 via the managed lifecycle function, 2 via the official dispatcher CLI).
Production deployment remains out of scope; stability, independent billing and
real admissions quality stay `NOT_MEASURED`. No gate, approval, Oracle or
evidence check was weakened.
