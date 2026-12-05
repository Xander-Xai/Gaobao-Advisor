#!/usr/bin/env python3
"""Deterministic fail-closed validation for the shared LLM governor.

Covers the two outage boundaries without a provider key, payment or network:

* startup: Redis required but unreachable / client missing -> rejecting backend;
* runtime: a healthy Redis client that goes down mid-run -> no local bypass;
* dev: ``local_fallback`` remains available and reports its degradation reason.

The two-process shared-quota check is a separate script,
``scripts/validate_llm_governor_two_process.py``.

Usage:
    python scripts/validate_governor_fail_closed.py [--out evidence.json]

Exit code 0 means every check passed. All labels are bounded; no credential,
prompt, provider response or private data is written to the evidence file.
"""

from __future__ import annotations

import argparse
import builtins
import json
import os
import sys
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from server.services.llm_governor import LLMGovernor, LLMQuotaExceeded, QuotaLimits  # noqa: E402

_GOVERNOR_ENV = (
    "REDIS_URL",
    "GAOBAO_LLM_GOVERNOR_BACKEND",
    "GAOBAO_LLM_GOVERNOR_FAILURE_MODE",
)


class _DownRedis:
    def ping(self):
        raise ConnectionError("redis unavailable")

    def eval(self, *args, **kwargs):
        raise ConnectionError("redis unavailable")

    def zremrangebyscore(self, *args, **kwargs):
        return 0

    def zcard(self, *args, **kwargs):
        return 0


class _FlakyRedis(_DownRedis):
    def __init__(self):
        self.down = False

    def ping(self):
        if self.down:
            return super().ping()
        return True

    def eval(self, *args, **kwargs):
        if self.down:
            return super().eval(*args, **kwargs)
        return [1, "lease", 0, 0, 0, 0]


def _limits() -> QuotaLimits:
    return QuotaLimits(rpm=100, tpm=100_000, max_concurrency=10, reserved_output_tokens=0)


@contextmanager
def _env(**values):
    saved = {name: os.environ.get(name) for name in _GOVERNOR_ENV}
    try:
        for name in _GOVERNOR_ENV:
            os.environ.pop(name, None)
        os.environ.update({k: str(v) for k, v in values.items()})
        yield
    finally:
        for name, value in saved.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value


def _rejection(governor: LLMGovernor, provider: str) -> dict:
    try:
        governor.acquire(provider)
    except LLMQuotaExceeded as exc:
        return {"rejected": True, "reason": str(exc.reason)}
    return {"rejected": False, "reason": "admitted"}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default="")
    args = parser.parse_args()

    checks: dict[str, dict] = {}
    with _env(REDIS_URL="redis://127.0.0.1:6399/0", GAOBAO_LLM_GOVERNOR_BACKEND="redis"):
        g = LLMGovernor(limits=_limits(), redis_client=_DownRedis())
        checks["startup_backend_redis"] = {
            "backend": g.backend_name,
            "required_redis": g.required_redis,
            "degradation_reason": g.degradation_reason,
            **_rejection(g, "fcredis-backend"),
        }

    with _env(
        REDIS_URL="redis://127.0.0.1:6399/0",
        GAOBAO_LLM_GOVERNOR_BACKEND="auto",
        GAOBAO_LLM_GOVERNOR_FAILURE_MODE="fail_closed",
    ):
        g = LLMGovernor(limits=_limits(), redis_client=_DownRedis())
        checks["startup_failure_mode"] = {
            "backend": g.backend_name,
            **_rejection(g, "fcredis-mode"),
        }

    real_import = builtins.__import__

    def _no_redis(name, *a, **kwargs):
        if name == "redis":
            raise ImportError("simulated missing redis client")
        return real_import(name, *a, **kwargs)

    with _env(REDIS_URL="redis://127.0.0.1:6379/0", GAOBAO_LLM_GOVERNOR_FAILURE_MODE="fail_closed"):
        builtins.__import__ = _no_redis
        try:
            g = LLMGovernor(limits=_limits())
        finally:
            builtins.__import__ = real_import
        checks["startup_missing_client"] = {
            "backend": g.backend_name,
            "degradation_reason": g.degradation_reason,
            **_rejection(g, "fcredis-missing"),
        }

    with _env(GAOBAO_LLM_GOVERNOR_BACKEND="redis"):
        client = _FlakyRedis()
        g = LLMGovernor(limits=_limits(), redis_client=client)
        lease = g.acquire("fcredis-runtime")
        g.settle(lease)
        client.down = True
        checks["runtime_outage"] = {
            "backend_before": "redis",
            "backend_after": g.backend_name,
            **_rejection(g, "fcredis-runtime"),
        }

    with _env(
        REDIS_URL="redis://127.0.0.1:6399/0",
        GAOBAO_LLM_GOVERNOR_BACKEND="auto",
        GAOBAO_LLM_GOVERNOR_FAILURE_MODE="local_fallback",
    ):
        g = LLMGovernor(limits=_limits(), redis_client=_DownRedis())
        lease = g.acquire("dev-local-fallback")
        g.settle(lease)
        checks["dev_local_fallback"] = {
            "backend": g.backend_name,
            "required_redis": g.required_redis,
            "degradation_reason": g.degradation_reason,
            "admitted": lease.backend == "local",
        }

    passed = {
        "startup_backend_redis": checks["startup_backend_redis"]["backend"] == "fail_closed"
        and checks["startup_backend_redis"]["rejected"]
        and checks["startup_backend_redis"]["reason"] == "redis_unavailable",
        "startup_failure_mode": checks["startup_failure_mode"]["backend"] == "fail_closed"
        and checks["startup_failure_mode"]["rejected"],
        "startup_missing_client": checks["startup_missing_client"]["backend"] == "fail_closed"
        and checks["startup_missing_client"]["degradation_reason"] == "redis_client_missing"
        and checks["startup_missing_client"]["rejected"],
        "runtime_outage": checks["runtime_outage"]["backend_after"] == "redis"
        and checks["runtime_outage"]["rejected"]
        and checks["runtime_outage"]["reason"] == "redis_unavailable",
        "dev_local_fallback": checks["dev_local_fallback"]["backend"] == "local"
        and checks["dev_local_fallback"]["admitted"]
        and checks["dev_local_fallback"]["degradation_reason"] == "redis_unreachable",
    }
    evidence = {
        "kind": "GOVERNOR_FAIL_CLOSED_DETERMINISTIC",
        "checks": checks,
        "passed": passed,
        "all_passed": all(passed.values()),
        "quota_kind": "NO_PROVIDER_CALL_DETERMINISTIC",
    }
    print(json.dumps(evidence, ensure_ascii=False, indent=2))
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(json.dumps(evidence, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0 if evidence["all_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
