#!/usr/bin/env python3
"""One formal-entry real-model research task on the shared Redis governor.

Sanitized reproduction of the private v3.2.1 acceptance script. It exercises
the real product path once: POST /api/v1/chat -> research form ->
POST /api/v1/chat/research-runs -> auto-authorization -> in-process research
supervisor -> Deep Agents -> fixed SQL -> Docker sandbox -> independent host
Oracle -> private report readback. No internal research function is called as
a substitute for the endpoint.

Opt-in: needs a real provider credential, a synthetic local cohort and a
digest-pinned sandbox image. The credential is read only from ``MINIMAX_API_KEY``
and is never logged or written to the evidence file.

Usage:
    MINIMAX_API_KEY=... ADMISSIONS_RESEARCH_IMAGE_ID=sha256:<digest> \\
    REDIS_URL=redis://127.0.0.1:6379/5 \\
    python benchmarks/research_redis_governor_e2e.py --work-dir /private/gaobao-redis-e2e

Exit code 0 means the task succeeded with RedisBackend and its provider usage
was recorded by the governor. This is synthetic engineering evidence, not a
production quota contract or an admission-quality claim.
"""

from __future__ import annotations

import argparse
import json
import os
import secrets
import shutil
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

DATASET_REF = "approved-catalog-v32-e2e-20261205"
APPROVAL_REF = "independent-operator-approval-redis-e2e"
MODEL_ID = "openai:MiniMax-M3.1-Flash"
PROVIDER = "api.minimax.cn"
SCOPE = {
    "school_ids": [1, 7],
    "major_id": 1,
    "province": "示例省·甲",
    "subject_type": "物理类",
    "batch": "本科批",
    "year_from": 2023,
    "year_to": 2025,
}


def configure(work_dir: Path, image_id: str) -> str:
    key = os.getenv("MINIMAX_API_KEY", "").strip()
    if not key:
        raise SystemExit("MINIMAX_API_KEY is required (never commit or log it)")
    work_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(work_dir, 0o700)
    for name in list(os.environ):
        if name.startswith(("MINIMAX_", "RESEARCH_LLM_", "OPENAI_", "LLM_")) and name != "MINIMAX_API_KEY":
            os.environ.pop(name, None)
    op_pw = secrets.token_urlsafe(24)
    journal = work_dir / "research.sqlite"
    shutil.copyfile(ROOT / "data" / "gaokao.db", work_dir / "synthetic.sqlite")
    os.environ.update(
        {
            "DATABASE_URL": f"sqlite:///{work_dir / 'synthetic.sqlite'}",
            "APP_ENV": "development",
            "ADMIN_ENABLED": "true",
            "ADMIN_TOKEN_SECRET": secrets.token_urlsafe(48),
            "ADMIN_RATE_LIMIT_BACKEND": "memory",
            "SESSION_SECRET": "redis-e2e-session-secret-" + secrets.token_hex(16),
            "ADMISSIONS_RESEARCH_ENABLED": "true",
            "ADMISSIONS_RESEARCH_USER_REQUESTS_ENABLED": "true",
            "ADMISSIONS_RESEARCH_EMERGENCY_STOP": "false",
            "ADMISSIONS_RESEARCH_DATASET_REF": DATASET_REF,
            "ADMISSIONS_RESEARCH_JOURNAL": str(journal),
            "ADMISSIONS_RESEARCH_MODEL_ID": MODEL_ID,
            "ADMISSIONS_RESEARCH_IMAGE_ID": image_id,
            "ADMISSIONS_RESEARCH_APPROVAL_REF": APPROVAL_REF,
            "ADMISSIONS_RESEARCH_AUTO_AUTHORIZE": "true",
            "ADMISSIONS_RESEARCH_WORKER_ENABLED": "true",
            "ADMISSIONS_RESEARCH_WORKER_BATCH": "1",
            "RESEARCH_LLM_PROVIDER": "minimax-m3-flash",
            "MINIMAX_API_KEY": key,
            "ENABLE_OUTBOUND_FETCH": "false",
            "SEMANTIC_MEMORY_ENABLED": "false",
            "USER_MEMORY_ENABLED": "false",
            "GAOBAO_PROVIDER_TIMEOUT_SECONDS": "120",
            "GAOBAO_LLM_REQUEST_LOG": str(work_dir / "llm-requests.jsonl"),
            "GAOBAO_LLM_GOVERNOR_ENABLED": "true",
            "GAOBAO_LLM_GOVERNOR_BACKEND": "redis",
            "GAOBAO_LLM_GOVERNOR_FAILURE_MODE": "fail_closed",
        }
    )
    from server.admin.auth import hash_password

    os.environ["ADMIN_USERS_JSON"] = json.dumps(
        [{"username": "redis-e2e-operator", "password_hash": hash_password(op_pw), "role": "operator"}],
        separators=(",", ":"),
    )
    return op_pw


def sse_events(text: str) -> list[dict]:
    out = []
    for line in text.split("\n"):
        if line.startswith("data: "):
            try:
                out.append(json.loads(line[6:]))
            except json.JSONDecodeError:
                pass
    return out


def governor_metrics() -> dict:
    from prometheus_client import REGISTRY, generate_latest

    return {
        line.split(" ", 1)[0]: float(line.rsplit(" ", 1)[1])
        for line in generate_latest(REGISTRY).decode().splitlines()
        if line and not line.startswith("#") and line.startswith("llm_governor_")
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--work-dir", required=True)
    parser.add_argument("--out", default="")
    args = parser.parse_args()
    image_id = os.getenv("ADMISSIONS_RESEARCH_IMAGE_ID", "").strip()
    if not image_id.startswith("sha256:") or len(image_id) != 71:
        raise SystemExit("ADMISSIONS_RESEARCH_IMAGE_ID must be a sha256:<64 hex> digest")
    redis_url = os.getenv("REDIS_URL", "").strip()
    if not redis_url.startswith(("redis://", "rediss://")):
        raise SystemExit("REDIS_URL must point to the shared governor Redis")
    work_dir = Path(args.work_dir).resolve()
    configure(work_dir, image_id)

    from fastapi.testclient import TestClient

    from server.agent.research_capability import research_execution_readiness
    from server.main import app
    from server.services.llm_governor import get_governor

    readiness = research_execution_readiness()
    governor = get_governor()
    if not readiness.enabled or governor.backend_name != "redis":
        raise SystemExit(f"readiness={readiness.enabled} backend={governor.backend_name}")
    evidence = {
        "kind": "REDIS_GOVERNOR_FORMAL_RESEARCH_E2E",
        "governor_backend": governor.backend_name,
        "required_redis": governor.required_redis,
        "sandbox_image": image_id,
        "model_id": MODEL_ID,
        "scope": SCOPE,
        "quota_kind": "LOCAL_ENGINEERING_TEST_QUOTA",
    }
    with TestClient(app) as client:
        session = "redis-e2e-lowrisk-1"
        chat = client.post(
            "/api/v1/chat",
            json={
                "session_id": session,
                "scene": "gaokao",
                "message": "请比较示例省·甲的两所合成院校在物理类本科批的近年录取情况，结合专业约束制定志愿方案",
            },
        )
        events = sse_events(chat.text)
        intent = [e for e in events if e.get("type") == "research_intent"]
        done = [e for e in events if e.get("type") == "done"]
        canonical = done[-1]["session_id"] if done else None
        auth = {"Authorization": "Bearer " + (done[-1]["session_token"] if done else "")}
        evidence["form"] = {
            "http_status": chat.status_code,
            "research_enabled": intent[-1].get("enabled") if intent else None,
        }
        created = client.post(
            "/api/v1/chat/research-runs",
            headers=auth,
            json={
                "session_id": canonical,
                "idempotency_key": f"redis-e2e-{secrets.token_hex(4)}",
                "scope": SCOPE,
            },
        )
        if created.status_code != 201:
            raise SystemExit(f"research run creation failed: {created.status_code}")
        run_id = created.json()["run_id"]
        final = None
        deadline = time.monotonic() + 420
        while time.monotonic() < deadline:
            res = client.get(f"/api/v1/chat/research-runs/{run_id}", headers=auth, params={"session_id": canonical})
            if res.status_code == 200:
                final = res.json()
                if final.get("status") not in ("PENDING_APPROVAL", "APPROVED", "RUNNING"):
                    break
            time.sleep(2)
        if final is None:
            raise SystemExit("poll timeout")
        result = final.get("result") or {}
        report_status = None
        if final.get("status") in ("SUCCEEDED", "NEEDS_REVIEW"):
            report_status = client.get(
                f"/api/v1/chat/research-runs/{run_id}/report",
                headers=auth,
                params={"session_id": canonical},
            ).status_code
        log = work_dir / "llm-requests.jsonl"
        calls = [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []
        usage_in = sum((c.get("usage") or {}).get("input_tokens") or 0 for c in calls)
        usage_out = sum((c.get("usage") or {}).get("output_tokens") or 0 for c in calls)
        evidence["run"] = {
            "status": final.get("status"),
            "result_status": result.get("status"),
            "analysis_groups": len((result.get("analysis") or {}).get("groups", [])),
            "report_http_status": report_status,
            "model_calls": len(calls),
            "provider_usage": {"input_tokens": usage_in, "output_tokens": usage_out},
        }

    metrics = governor_metrics()

    def _total(decision: str, *, detail: str | None = None) -> float:
        # Only ``*_total`` counters are counts. ``*_created`` is a creation
        # timestamp gauge (Unix seconds) and must never be summed as a count.
        return sum(
            value
            for key, value in metrics.items()
            if key.startswith("llm_governor_requests_total{")
            and f'decision="{decision}"' in key
            and (detail is None or f'detail="{detail}"' in key)
        )

    admitted_redis = _total("admitted", detail="redis")
    evidence["governor"] = {
        "admitted_redis": admitted_redis,
        "rejected": _total("rejected"),
        "settle_errors": _total("settle_error"),
        "concurrency_after": governor.concurrency(PROVIDER),
    }
    evidence["passed"] = (
        evidence["run"]["status"] == "SUCCEEDED"
        and evidence["run"]["result_status"] == "VERIFIED_RESEARCH"
        and evidence["run"]["analysis_groups"] == 6
        and report_status == 200
        and admitted_redis == len(calls)
        and usage_in + usage_out > 0
        and evidence["governor"]["settle_errors"] == 0
        and evidence["governor"]["concurrency_after"] == 0
    )
    print(json.dumps(evidence, ensure_ascii=False, indent=2))
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(json.dumps(evidence, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0 if evidence["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
