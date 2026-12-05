#!/usr/bin/env python3
"""Two-process shared-quota validation for the Redis LLM governor.

Runs two *separate OS processes*, each with its own ``LLMGovernor`` instance and
its own Redis connection, against the same provider key. It proves quota is
enforced across processes through Redis, not just inside one interpreter, and
that every admitted lease is released (concurrency returns to zero).

Usage:
    REDIS_URL=redis://127.0.0.1:6379/0 python scripts/validate_llm_governor_two_process.py \
        --rpm 5 --per-process 10 --tags api,worker [--out evidence.json]

Exit code 0 means both processes used RedisBackend, combined admissions never
exceeded the test quota and all leases were released. This uses an
operator-supplied TEST quota; it is not a real provider contract.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
import uuid

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)


def _worker(provider: str, rpm: int, attempts: int, tag: str) -> dict:
    from server.services.llm_governor import LLMGovernor, LLMQuotaExceeded, QuotaLimits

    limits = QuotaLimits(rpm=rpm, tpm=10_000_000, max_concurrency=50, reserved_output_tokens=10)
    governor = LLMGovernor(limits=limits, force_backend="redis")
    if governor.backend_name != "redis":
        print(json.dumps({"tag": tag, "error": "redis backend unavailable"}))
        return {"tag": tag, "error": "redis backend unavailable"}
    admitted = 0
    rejected = 0
    reasons: dict[str, int] = {}
    for _ in range(attempts):
        try:
            lease = governor.acquire(provider, estimated_input_tokens=10)
            admitted += 1
            governor.settle(lease, input_tokens=10, output_tokens=0)
        except LLMQuotaExceeded as exc:
            rejected += 1
            reasons[str(exc.reason)] = reasons.get(str(exc.reason), 0) + 1
    return {
        "tag": tag,
        "backend": governor.backend_name,
        "admitted": admitted,
        "rejected": rejected,
        "reasons": reasons,
        "concurrency_after_release": governor.concurrency(provider),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--rpm", type=int, default=5)
    parser.add_argument("--per-process", type=int, default=10)
    parser.add_argument("--tags", default="api,worker")
    parser.add_argument("--out", default="")
    args = parser.parse_args()

    if not os.getenv("REDIS_URL", "").startswith(("redis://", "rediss://")):
        print("REDIS_URL must point at a reachable Redis instance", file=sys.stderr)
        return 2

    provider = "twoproc-" + uuid.uuid4().hex[:10]
    # Purge any stale keys for this provider.
    import redis

    client = redis.Redis.from_url(os.environ["REDIS_URL"], decode_responses=True)
    stale = list(client.scan_iter(f"gaobao:llm:v1:{provider}:*"))
    if stale:
        client.delete(*stale)

    tags = [part.strip() for part in args.tags.split(",") if part.strip()]
    if len(tags) != 2:
        print("--tags must name exactly two processes, e.g. api,worker", file=sys.stderr)
        return 2
    cmd = [
        sys.executable,
        os.path.abspath(__file__),
        "--child",
        "--provider",
        provider,
        "--rpm",
        str(args.rpm),
        "--per-process",
        str(args.per_process),
        "--tag",
        "IGNORED",
    ]
    started = time.monotonic()
    procs = []
    for tag in tags:
        child_cmd = cmd[:]
        child_cmd[child_cmd.index("--tag") + 1] = tag
        procs.append(subprocess.Popen(child_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True))
    results = []
    for proc in procs:
        out, err = proc.communicate(timeout=120)
        line = [ln for ln in out.splitlines() if ln.strip().startswith("{")]
        if not line:
            print(f"child failed: {err}", file=sys.stderr)
            return 1
        results.append(json.loads(line[-1]))
    elapsed = round(time.monotonic() - started, 3)

    total_admitted = sum(r.get("admitted", 0) for r in results)
    total_rejected = sum(r.get("rejected", 0) for r in results)
    violations = max(0, total_admitted - args.rpm)
    backends = {r.get("backend") for r in results}
    released = all(r.get("concurrency_after_release") == 0 for r in results)
    summary = {
        "provider": provider,
        "rpm_quota": args.rpm,
        "processes": len(results),
        "process_tags": tags,
        "per_process_attempts": args.per_process,
        "total_requests": total_admitted + total_rejected,
        "admitted": total_admitted,
        "rejected": total_rejected,
        "quota_violations": violations,
        "shared_backend": backends.pop() if len(backends) == 1 else sorted(backends),
        "leases_released": released,
        "children": results,
        "elapsed_seconds": elapsed,
        "quota_kind": "LOCAL_ENGINEERING_TEST_QUOTA",
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump(summary, f, ensure_ascii=False, indent=2)

    stale = list(client.scan_iter(f"gaobao:llm:v1:{provider}:*"))
    if stale:
        client.delete(*stale)
    return 0 if violations == 0 and released and summary["shared_backend"] == "redis" else 1


if __name__ == "__main__":
    if "--child" in sys.argv:
        argv = sys.argv[sys.argv.index("--child") + 1 :]
        child = argparse.ArgumentParser()
        child.add_argument("--provider", required=True)
        child.add_argument("--rpm", type=int, required=True)
        child.add_argument("--per-process", type=int, required=True)
        child.add_argument("--tag", required=True)
        ns = child.parse_args(argv)
        print(json.dumps(_worker(ns.provider, ns.rpm, ns.per_process, ns.tag)))
    else:
        raise SystemExit(main())
