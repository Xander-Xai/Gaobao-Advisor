# Benchmarks

Synthetic-data, dedicated-database benchmarks. They do **not** use the business
database and are not production SLA claims.

## Safety

- MySQL URL must contain `benchmark` or `test`, must not equal `DATABASE_URL`,
  and must be empty or carry `_gaobao_benchmark_ownership`.
- Redis tests use a dedicated queue key; worker benchmark uses a random
  `gaobao:bench:worker:<uuid>` key and never FLUSHDB.
- Only synthetic data is generated.

## Agent and business evaluation

The no-provider decision-card baseline runs the frozen eight-case synthetic
suite against an independent SQL oracle and preserves development/Holdout
results:

```bash
python -m benchmarks.decision_card_business_eval --out /tmp/gaobao-business-baseline.json
```

The context harness can run a scripted, no-network contract smoke:

```bash
python -m benchmarks.context_ab_eval --scripted-smoke --out-dir /tmp/gaobao-context-smoke
```

Scripted results are not model comparisons: provider tokens, real admissions
accuracy, billing, and real-user quality remain `NOT_MEASURED`. Real-model
commands require a separately approved model and explicit budget. Approved
real-data research receipts are evaluated offline using the [authorized
research evaluation contract](../docs/validation/authorized-research-eval.md).
The 2026-12-02 frozen 39-case real-model run is recorded in the [business
evaluation receipt](../docs/validation/real-model-eval-20261202.md); its
private raw receipts are intentionally not in Git.
Do not treat the admin synthetic decision-card API as user-facing volunteer-plan
review.

The independent structured-fact Oracle probe is offline and does not call a
provider:

```bash
python -m benchmarks.independent_oracle_probe
python -m pytest benchmarks/test_independent_oracle_probe.py -q --no-cov
```

It is a directed adversarial regression suite, not a blind holdout. Its current
labels and scope are documented in
[`independent_oracle_probe.md`](independent_oracle_probe.md).

Real-model Context and Skills evidence for 2026-12-03 is recorded in
[`docs/validation/minimax-final-acceptance-20261203.md`](../docs/validation/minimax-final-acceptance-20261203.md):
Context input tokens fell 7.87% with equal pooled quality; staged Skills
improved one task to 8/8 but at 34,534 prompt tokens versus 7,250. Neither result
is a production or real-admissions accuracy claim.

## Admin SQL/repository benchmark

```bash
MYSQL_BENCH_URL='mysql+pymysql://root:benchroot@127.0.0.1:3307/gaobao_benchmark?charset=utf8mb4' \
python -m benchmarks.mysql_admin_benchmark \
  --schools 2000 --scores-per-school 5 \
  --audit-rows 50000 --job-rows 2000 \
  --concurrency 10 --warmup 3 --repeat 10 \
  --json-out docs/performance/results/medium-admin.json
```

It measures repository/SQL latency (not HTTP), p50/p95/p99, throughput, error
rate, EXPLAIN ANALYZE plans, and an audit-index Before/After experiment.

## Worker throughput

```bash
MYSQL_BENCH_URL='mysql+pymysql://root:benchroot@127.0.0.1:3307/gaobao_benchmark?charset=utf8mb4' \
REDIS_BENCH_URL='redis://127.0.0.1:6380/0' \
python -m benchmarks.worker_throughput \
  --workers 1 2 4 --jobs 50 --schools 500 --scores-per-school 5 \
  --json-out docs/performance/results/worker-1-2-4.json
```

Each scenario resets only the guarded benchmark schema, creates synthetic
quality jobs, dispatches to Redis, starts real worker processes, and verifies
terminal DB state (not just HTTP 202).

## Results

See `docs/performance/mysql-benchmark.md` and `docs/performance/results/*.json`.
