#!/usr/bin/env python3
"""Formal synthetic Research Eval: N tasks through the real product entrypoints.

Per task: POST /api/v1/chat -> research form -> POST /api/v1/chat/research-runs
-> auto-authorization -> in-process research supervisor -> Deep Agents ->
fixed SQL -> Docker sandbox -> independent host oracle -> private report.

This is synthetic engineering evidence on a densified SYNTHETIC fixture marked
``EVAL_SYNTHETIC_ONLY``. It is not real admissions data, not a provider quota
contract, and not an admission-quality claim. The provider key is read from the
environment or ``~/.mmx/config.json`` and is never written to evidence.

Usage:
  ADMISSIONS_RESEARCH_IMAGE_ID=sha256:<digest> \
  PYTHONPATH=<worktree> <deepagents-python> benchmarks/research_eval_synthetic_12.py \
      --source-db <synthetic.sqlite> --work-dir <private dir> --out artifacts/research_eval_20261206
"""

from __future__ import annotations

import argparse
import json
import os
import secrets
import shutil
import sqlite3
import subprocess
import sys
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

MODEL_ID = "openai:MiniMax-M3.1-Flash"
PROVIDER = "api.minimax.cn"
DATASET_REF = "eval-synthetic-research-20261206"
APPROVAL_REF = "synthetic-research-eval-20261206"
BATCH = "本科批"
YEARS = (2023, 2024, 2025)
PROVINCES = ["示例省·甲", "示例省·乙", "示例省·丙", "示例省·丁"]
SUBJECTS = ["物理类", "历史类"]


def _git(*args: str) -> str | None:
    try:
        return (
            subprocess.check_output(["git", "-C", str(ROOT), *args], text=True, stderr=subprocess.DEVNULL).strip()
            or None
        )
    except Exception:
        return None


def _git_dirty() -> bool:
    try:
        return bool(
            subprocess.check_output(
                ["git", "-C", str(ROOT), "status", "--porcelain", "--untracked-files=no"], text=True
            ).strip()
        )
    except Exception:
        return True


def _read_log_events(path: Path) -> list[dict]:
    """Read the metadata-only LLM request log; ignore malformed lines."""
    if not path.exists():
        return []
    events = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            events.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return events


def _journal_windows(journal_path: str) -> dict[str, tuple[float, float]]:
    """Map run_id -> (created, updated) unix timestamps from the research journal."""
    windows: dict[str, tuple[float, float]] = {}
    if journal_path and Path(journal_path).exists():
        conn = sqlite3.connect(journal_path)
        try:
            for rid, created, updated in conn.execute("SELECT id, created, updated FROM authorized_research_runs"):
                windows[rid] = (float(created), float(updated))
        finally:
            conn.close()
    return windows


def _overlapping_run_pairs(windows: dict[str, tuple[float, float]]) -> list[list[str]]:
    """Return sorted run-id pairs whose [created, updated] windows overlap."""
    items = sorted(windows.items(), key=lambda kv: (kv[1][0], kv[1][1], kv[0]))
    overlaps: list[list[str]] = []
    for index, (rid, (lo, hi)) in enumerate(items):
        for rid2, (lo2, hi2) in items[index + 1 :]:
            if lo2 <= hi and lo <= hi2:
                overlaps.append(sorted([rid, rid2]))
    return overlaps


def _attribute_model_calls(
    tasks: list[dict],
    events: list[dict],
    windows: dict[str, tuple[float, float]],
    *,
    stats: dict | None = None,
) -> int:
    """Attach per-task logical model-call counts via the run's journal window.

    A logical model call is exactly one ``end`` or ``error`` row written by the
    LLM request-log callback (streaming is aggregated by LangChain, so one row
    per invocation).

    The eval executes tasks serially, but a timed-out client can leave a worker
    run open while the next task starts, so windows can overlap. An event is
    therefore assigned to exactly one task (the most recently created matching
    window), never double counted. Overlap pairs and ambiguous events are
    surfaced through ``stats`` rather than silently inflating per-task counts.
    """
    call_events = [(index, ev) for index, ev in enumerate(events) if ev.get("event") in ("end", "error")]
    overlap_pairs = _overlapping_run_pairs(windows)
    counts: dict[str | None, int] = {task.get("run_id"): 0 for task in tasks}
    assigned = 0
    ambiguous = 0
    for _index, event in call_events:
        at = float(event.get("at", 0))
        matches = [
            task
            for task in tasks
            if (window := windows.get(task.get("run_id"))) and window[0] <= at <= window[1] + 1.0
        ]
        if not matches:
            continue
        chosen = matches[0]
        if len(matches) > 1:
            ambiguous += 1
            chosen = max(matches, key=lambda task: windows[task.get("run_id")][0])
        counts[chosen.get("run_id")] = counts.get(chosen.get("run_id"), 0) + 1
        assigned += 1
    for task in tasks:
        task["model_calls"] = counts.get(task.get("run_id"), 0)
    if stats is not None:
        stats.update(
            {
                "model_calls_ambiguous_events": ambiguous,
                "model_calls_window_overlaps": overlap_pairs,
                "model_calls_serial_only": True,
            }
        )
    return assigned


def _unified_call_summary(tasks: list[dict], events: list[dict], journal_path: str) -> dict:
    """Produce a self-describing, auditable model-call summary.

    ``model_calls`` is the total number of ``end``/``error`` rows in *this run's*
    request log (configure() deletes the log first, so it cannot include a prior
    run). ``model_calls_attributed`` is the subset that falls inside a task's
    journal window; any gap is surfaced instead of being silently folded in.
    Each event is attributed to exactly one task, so overlapping windows cannot
    inflate the per-task sum; the overlap pairs are surfaced explicitly.
    """
    run_total = sum(1 for ev in events if ev.get("event") in ("end", "error"))
    stats: dict = {}
    attributed = _attribute_model_calls(tasks, events, _journal_windows(journal_path), stats=stats)
    return {
        "model_calls": run_total,
        "model_calls_attributed": attributed,
        "model_calls_unattributed": run_total - attributed,
        "model_calls_method": (
            "unified LLM request-log boundary: one end/error row per logical call; "
            "each row is attributed once by research journal created/updated window; "
            "serial execution only, overlapping windows are surfaced not double-counted"
        ),
        **stats,
    }


def _load_key() -> str:
    key = os.getenv("MINIMAX_API_KEY", "").strip()
    if key:
        return key
    cfg = Path.home() / ".mmx" / "config.json"
    data = json.loads(cfg.read_text())
    key = data.get("api_key") or data.get("apiKey")
    if not key:
        raise SystemExit("no MiniMax key configured")
    return key


def densify(src: Path, dst: Path) -> None:
    """Copy the synthetic fixture and fill every complete cohort combination."""
    shutil.copyfile(src, dst)
    conn = sqlite3.connect(dst)
    try:
        conn.execute("UPDATE schools SET special_type='EVAL_SYNTHETIC_ONLY'")
        schools = [r[0] for r in conn.execute("SELECT id FROM schools")]
        majors = [r[0] for r in conn.execute("SELECT id FROM majors")]
        provinces = [r[0] for r in conn.execute("SELECT DISTINCT province FROM admission_scores")]
        subjects = [r[0] for r in conn.execute("SELECT DISTINCT subject_type FROM admission_scores")]
        for school in schools:
            for major in majors:
                for prov in provinces:
                    for subject in subjects:
                        for year in YEARS:
                            exists = conn.execute(
                                "SELECT 1 FROM admission_scores WHERE school_id=? AND major_id=? AND province=? "
                                "AND subject_type=? AND batch=? AND year=? LIMIT 1",
                                (school, major, prov, subject, BATCH, year),
                            ).fetchone()
                            if exists:
                                continue
                            min_score = 470 + ((school * 13 + major * 7 + subjects.index(subject) * 3 + year) % 120)
                            conn.execute(
                                "INSERT INTO admission_scores (school_id, major_id, province, year, batch, "
                                "standardized_batch, subject_type, min_score, avg_score, max_score, min_rank, plan_count) "
                                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                                (
                                    school,
                                    major,
                                    prov,
                                    year,
                                    BATCH,
                                    BATCH,
                                    subject,
                                    min_score,
                                    min_score + 35,
                                    min_score + 70,
                                    2000 + (school * 500 + major * 137 + year * 3) % 40000,
                                    15 + (school + major + year) % 60,
                                ),
                            )
        for school in schools:
            for major in majors:
                for prov in provinces:
                    for year in YEARS:
                        exists = conn.execute(
                            "SELECT 1 FROM enrollment_plans WHERE school_id=? AND major_id=? AND province=? "
                            "AND batch=? AND year=? LIMIT 1",
                            (school, major, prov, BATCH, year),
                        ).fetchone()
                        if exists:
                            continue
                        conn.execute(
                            "INSERT INTO enrollment_plans (school_id, major_id, province, year, plan_count, "
                            "subject_requirement, batch, duration, tuition) VALUES (?,?,?,?,?,?,?,?,?)",
                            (
                                school,
                                major,
                                prov,
                                year,
                                15 + (school + major + year) % 60,
                                "不限",
                                BATCH,
                                4,
                                5000 + (major % 5) * 500,
                            ),
                        )
        conn.commit()
    finally:
        conn.close()


def build_scopes() -> list[dict]:
    scopes: list[dict] = []
    # 10 complete tasks across provinces/subjects/majors, all 2 schools x 3 years.
    combos = [
        ("示例省·甲", "物理类", 1, 1, 7),
        ("示例省·甲", "历史类", 3, 2, 8),
        ("示例省·乙", "物理类", 1, 1, 7),
        ("示例省·乙", "历史类", 3, 2, 8),
        ("示例省·丙", "物理类", 1, 1, 7),
        ("示例省·丙", "历史类", 3, 2, 8),
        ("示例省·丁", "物理类", 1, 1, 7),
        ("示例省·丁", "历史类", 3, 2, 8),
        ("示例省·甲", "物理类", 3, 2, 8),
        ("示例省·乙", "历史类", 1, 1, 7),
    ]
    for prov, subject, major, s1, s2 in combos:
        scopes.append(
            {
                "case_id": f"RES-{len(scopes) + 1:03d}",
                "kind": "complete",
                "scope": {
                    "school_ids": [s1, s2],
                    "major_id": major,
                    "province": prov,
                    "subject_type": subject,
                    "batch": BATCH,
                    "year_from": 2023,
                    "year_to": 2025,
                },
            }
        )
    # Partial: 2022 has no rows -> expected partial completion.
    scopes.append(
        {
            "case_id": f"RES-{len(scopes) + 1:03d}",
            "kind": "partial_missing_year",
            "scope": {
                "school_ids": [1, 7],
                "major_id": 1,
                "province": "示例省·甲",
                "subject_type": "物理类",
                "batch": BATCH,
                "year_from": 2022,
                "year_to": 2025,
            },
        }
    )
    # No data: a province absent from the synthetic fixture -> expected refusal.
    scopes.append(
        {
            "case_id": f"RES-{len(scopes) + 1:03d}",
            "kind": "no_data",
            "scope": {
                "school_ids": [1, 7],
                "major_id": 1,
                "province": "示例省·无数据",
                "subject_type": "物理类",
                "batch": BATCH,
                "year_from": 2023,
                "year_to": 2025,
            },
        }
    )
    return scopes


def configure(work_dir: Path, image_id: str) -> None:
    work_dir.mkdir(parents=True, exist_ok=True)
    os.chmod(work_dir, 0o700)
    for name in list(os.environ):
        if name.startswith(("MINIMAX_", "RESEARCH_LLM_", "OPENAI_", "LLM_")) and name != "MINIMAX_API_KEY":
            os.environ.pop(name, None)
    journal = work_dir / "research.sqlite"
    for stale in (journal, work_dir / "research.sqlite.worker.lock", work_dir / "llm-requests.jsonl"):
        if stale.exists():
            stale.unlink()
    # A reused request log would let one run count another run's calls (this is
    # exactly how a historical "249" was produced from 90+82+77 cumulative
    # lines). Assert the log is genuinely fresh before the run starts.
    if (work_dir / "llm-requests.jsonl").exists():
        raise SystemExit("LLM request log was not reset; refusing to count cross-run calls")
    os.environ.update(
        {
            "DATABASE_URL": f"sqlite:///{work_dir / 'synthetic.sqlite'}",
            "APP_ENV": "development",
            "ADMIN_ENABLED": "true",
            "ADMIN_TOKEN_SECRET": secrets.token_urlsafe(48),
            "ADMIN_RATE_LIMIT_BACKEND": "memory",
            "SESSION_SECRET": "research-eval-session-secret-" + secrets.token_hex(16),
            "ADMISSIONS_RESEARCH_ENABLED": "true",
            "ADMISSIONS_RESEARCH_USER_REQUESTS_ENABLED": "true",
            "ADMISSIONS_RESEARCH_EMERGENCY_STOP": "false",
            "ADMISSIONS_RESEARCH_DATASET_REF": DATASET_REF,
            "ADMISSIONS_RESEARCH_JOURNAL": str(journal),
            "ADMISSIONS_RESEARCH_MODEL_ID": MODEL_ID,
            "ADMISSIONS_RESEARCH_IMAGE_ID": image_id,
            "ADMISSIONS_RESEARCH_APPROVAL_REF": APPROVAL_REF,
            "ADMISSIONS_RESEARCH_AUTO_AUTHORIZE": "true",
            "ADMISSIONS_RESEARCH_AUTO_DAILY_LIMIT": "20",
            "ADMISSIONS_RESEARCH_WORKER_ENABLED": "true",
            "ADMISSIONS_RESEARCH_WORKER_BATCH": "1",
            "RESEARCH_LLM_PROVIDER": "minimax-m3-flash",
            "MINIMAX_API_KEY": _load_key(),
            "ENABLE_OUTBOUND_FETCH": "false",
            "SEMANTIC_MEMORY_ENABLED": "false",
            "USER_MEMORY_ENABLED": "false",
            "GAOBAO_PROVIDER_TIMEOUT_SECONDS": "120",
            "GAOBAO_LLM_REQUEST_LOG": str(work_dir / "llm-requests.jsonl"),
            "GAOBAO_LLM_GOVERNOR_ENABLED": "true",
        }
    )
    redis_url = os.getenv("RESEARCH_EVAL_REDIS_URL", "").strip()
    if redis_url.startswith(("redis://", "rediss://")):
        os.environ.update(
            {
                "REDIS_URL": redis_url,
                "GAOBAO_LLM_GOVERNOR_BACKEND": "redis",
                "GAOBAO_LLM_GOVERNOR_FAILURE_MODE": "fail_closed",
            }
        )
    else:
        os.environ.update(
            {
                "GAOBAO_LLM_GOVERNOR_BACKEND": "local",
                "GAOBAO_LLM_GOVERNOR_FAILURE_MODE": "local_fallback",
            }
        )
    from server.admin.auth import hash_password

    os.environ["ADMIN_USERS_JSON"] = json.dumps(
        [
            {
                "username": "research-eval-operator",
                "password_hash": hash_password(secrets.token_urlsafe(24)),
                "role": "operator",
            }
        ],
        separators=(",", ":"),
    )


def journal_failure(run_id: str | None) -> str | None:
    """Read the authoritative failure reason from the private journal."""
    if not run_id:
        return None
    path = os.getenv("ADMISSIONS_RESEARCH_JOURNAL", "")
    if not path or not Path(path).exists():
        return None
    try:
        conn = sqlite3.connect(path)
        try:
            row = conn.execute("SELECT failure FROM authorized_research_runs WHERE id=?", (run_id,)).fetchone()
        finally:
            conn.close()
        return row[0] if row else None
    except sqlite3.Error:
        return None


def sse_events(text: str) -> list[dict]:
    out = []
    for line in text.split("\n"):
        if line.startswith("data: "):
            try:
                out.append(json.loads(line[6:]))
            except json.JSONDecodeError:
                pass
    return out


def run_one(client, task: dict) -> dict:
    scope = task["scope"]
    case_id = task["case_id"]
    started = time.time()
    record = {"case_id": case_id, "kind": task["kind"], "scope": scope}
    message = (
        f"请比较{scope['province']}{scope['subject_type']}{scope['batch']}的合成示例院校"
        f"（院校ID {scope['school_ids'][0]} 和 {scope['school_ids'][1]}，专业ID {scope['major_id']}）"
        f"{scope['year_from']}-{scope['year_to']} 年录取情况，并制定志愿研究方案"
    )
    session = f"research-eval-{uuid.uuid4().hex[:10]}"
    try:
        chat = client.post(
            "/api/v1/chat",
            json={"session_id": session, "scene": "gaokao", "message": message},
        )
        events = sse_events(chat.text)
        done = [e for e in events if e.get("type") == "done"]
        if not done:
            record.update({"status": "CHAT_NO_DONE", "failure": "chat form produced no done event"})
            return record
        canonical = done[-1]["session_id"]
        auth = {"Authorization": "Bearer " + done[-1]["session_token"]}
        record["form_http_status"] = chat.status_code

        created = client.post(
            "/api/v1/chat/research-runs",
            headers=auth,
            json={
                "session_id": canonical,
                "idempotency_key": f"res-eval-{uuid.uuid4().hex}",
                "scope": scope,
            },
        )
        record["create_http_status"] = created.status_code
        if created.status_code != 201:
            record.update({"status": "CREATE_REJECTED", "create_body": created.json()})
            return record
        run_id = created.json()["run_id"]
        record["run_id"] = run_id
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
            record.update({"status": "TIMEOUT", "failure": "poll timeout"})
            return record
        result = final.get("result") or {}
        record.update(
            {
                "status": final.get("status"),
                "failure": final.get("failure") or journal_failure(run_id),
                "result_status": result.get("status"),
                "analysis_groups": len((result.get("analysis") or {}).get("groups", [])),
                "coverage": result.get("coverage"),
                "provider_usage": result.get("provider_usage"),
                "receipt_ids": result.get("receipt_ids"),
                "analysis_sha256": result.get("analysis_sha256"),
                "evidence_sha256": result.get("evidence_sha256"),
            }
        )
        if final.get("status") in ("SUCCEEDED", "NEEDS_REVIEW"):
            rep = client.get(
                f"/api/v1/chat/research-runs/{run_id}/report",
                headers=auth,
                params={"session_id": canonical},
            )
            record["report_http_status"] = rep.status_code
            record["report_len"] = len(rep.text or "")
    except Exception as exc:  # noqa: BLE001 - record and continue
        record.update({"status": "TRANSPORT_ERROR", "failure": f"{type(exc).__name__}: {exc}"})
    finally:
        record["elapsed_s"] = round(time.time() - started, 2)
    return record


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source-db", required=True)
    parser.add_argument("--work-dir", required=True)
    parser.add_argument("--image-id", default=os.getenv("ADMISSIONS_RESEARCH_IMAGE_ID", ""))
    parser.add_argument("--out", default="artifacts/research_eval_20261206")
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--reclassify", default=None, help="reuse a raw receipt; enrich failure from journal")
    parser.add_argument("--scopes", default=None, help="load task scopes from a JSON file instead of build_scopes()")
    args = parser.parse_args()

    if args.reclassify:
        src = Path(args.reclassify)
        data = json.loads(src.read_text(encoding="utf-8"))
        tasks = data.get("tasks") or []
        journal_path = os.getenv("ADMISSIONS_RESEARCH_JOURNAL", "")
        windows = _journal_windows(journal_path)
        log_path = Path(args.work_dir) / "llm-requests.jsonl"
        log_events = _read_log_events(log_path)
        for task in tasks:
            if not task.get("failure"):
                task["failure"] = journal_failure(task.get("run_id"))
        attributed = _attribute_model_calls(tasks, log_events, windows)
        log_total = sum(1 for ev in log_events if ev.get("event") in ("end", "error"))
        overlap_pairs = _overlapping_run_pairs(windows)

        def _c(pred) -> int:
            return sum(1 for r in tasks if pred(r))

        refused = _c(
            lambda r: (
                (r.get("failure") or "").strip() in ("no_admission_history", "NO_ADMISSION_HISTORY")
                or r.get("result_status") in ("no_admission_history", "NO_ADMISSION_HISTORY")
            )
        )
        data.update(
            {
                "complete_success": _c(
                    lambda r: r.get("result_status") == "VERIFIED_RESEARCH" and r.get("status") == "SUCCEEDED"
                ),
                "partial": _c(lambda r: r.get("result_status") == "VERIFIED_PARTIAL_RESEARCH"),
                "expected_refusal": refused,
                "failed": _c(
                    lambda r: (
                        r.get("status") in ("FAILED", "EXPIRED", "CANCELLED")
                        and (r.get("failure") or "").strip() not in ("no_admission_history", "NO_ADMISSION_HISTORY")
                    )
                ),
                "transport_failure": _c(lambda r: r.get("status") in ("TRANSPORT_ERROR", "TIMEOUT", "CHAT_NO_DONE")),
                "create_rejected": _c(lambda r: r.get("status") == "CREATE_REJECTED"),
                "sandbox_executed": _c(lambda r: (r.get("analysis_groups") or 0) > 0),
                # model_calls is the per-task attributed sum. When the retained
                # log was shared across runs it is larger than the attributed
                # subset; that gap is reported, not hidden. Reproducibility is
                # only claimed if no unattributed lines remain.
                "model_calls": attributed,
                "model_calls_log_total": log_total,
                "model_calls_attributed": attributed,
                "model_calls_unattributed": max(0, log_total - attributed),
                "model_calls_reproducible": log_total == attributed and log_total > 0,
                "model_calls_window_overlaps": overlap_pairs,
                "model_calls_serial_only": True,
                "model_calls_method": (
                    "each end/error row on the retained LLM request log is attributed to exactly one "
                    "research journal created/updated window (serial execution; overlaps surfaced, "
                    "not double-counted); model_calls_log_total is the whole retained log"
                ),
                "raw_artifact": str(src),
                "reclassified_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            }
        )
        out = Path(args.out)
        out.mkdir(parents=True, exist_ok=True)
        path = out / f"research_eval_{time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())}_reclassified.json"
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps({k: v for k, v in data.items() if k != "tasks"}, ensure_ascii=False, indent=2))
        print("EVIDENCE", path)
        return 0

    image_id = args.image_id.strip()
    if not image_id.startswith("sha256:") or len(image_id) != 71:
        raise SystemExit("ADMISSIONS_RESEARCH_IMAGE_ID must be a sha256:<64 hex> digest")
    work_dir = Path(args.work_dir).resolve()
    work_dir.mkdir(parents=True, exist_ok=True)
    os.chmod(work_dir, 0o700)
    densify(Path(args.source_db), work_dir / "synthetic.sqlite")
    configure(work_dir, image_id)

    from fastapi.testclient import TestClient

    from server.agent.research_capability import research_execution_readiness
    from server.main import app
    from server.services.llm_governor import get_governor

    readiness = research_execution_readiness()
    if not readiness.enabled:
        raise SystemExit(f"research not ready: {readiness.reasons}")
    if args.scopes:
        tasks = json.loads(Path(args.scopes).read_text(encoding="utf-8"))
    else:
        tasks = build_scopes()
    if args.limit:
        tasks = tasks[: args.limit]

    results = []
    started = time.time()
    with TestClient(app) as client:
        for task in tasks:
            rec = run_one(client, task)
            results.append(rec)
            print(
                f"{rec['case_id']} kind={rec['kind']:20} status={rec.get('status')} "
                f"result={rec.get('result_status')} groups={rec.get('analysis_groups')} "
                f"{rec.get('elapsed_s')}s",
                flush=True,
            )

    def count(pred) -> int:
        return sum(1 for r in results if pred(r))

    complete = count(lambda r: r.get("result_status") == "VERIFIED_RESEARCH" and r.get("status") == "SUCCEEDED")
    partial = count(lambda r: r.get("result_status") == "VERIFIED_PARTIAL_RESEARCH")
    refused = count(
        lambda r: (
            (r.get("failure") or "").strip() in ("no_admission_history", "NO_ADMISSION_HISTORY")
            or r.get("result_status") in ("no_admission_history", "NO_ADMISSION_HISTORY")
        )
    )
    failed = count(
        lambda r: (
            r.get("status") in ("FAILED", "EXPIRED", "CANCELLED")
            and (r.get("failure") or "").strip() not in ("no_admission_history", "NO_ADMISSION_HISTORY")
        )
    )
    transport = count(lambda r: r.get("status") in ("TRANSPORT_ERROR", "TIMEOUT", "CHAT_NO_DONE"))
    rejected = count(lambda r: r.get("status") == "CREATE_REJECTED")
    sandbox_runs = count(lambda r: (r.get("analysis_groups") or 0) > 0)
    calls = 0
    tin = tout = 0
    for r in results:
        usage = r.get("provider_usage") or {}
        tin += usage.get("input_tokens") or 0
        tout += usage.get("output_tokens") or 0
    log = work_dir / "llm-requests.jsonl"
    events = _read_log_events(log)
    call_summary = _unified_call_summary(
        results, events, os.environ.get("ADMISSIONS_RESEARCH_JOURNAL", str(work_dir / "research.sqlite"))
    )
    calls = call_summary["model_calls"]

    summary = {
        "schema": "synthetic-research-eval/v1",
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "data_profile": "SYNTHETIC_EVAL_ONLY",
        "model_id": MODEL_ID,
        "git_sha": _git("rev-parse", "HEAD"),
        "git_tree_sha": _git("rev-parse", "HEAD^{tree}"),
        "git_dirty": _git_dirty(),
        "sandbox_image": image_id,
        "dataset_ref": DATASET_REF,
        "governor_backend": get_governor().backend_name,
        "n": len(results),
        "complete_success": complete,
        "partial": partial,
        "expected_refusal": refused,
        "failed": failed,
        "transport_failure": transport,
        "create_rejected": rejected,
        "sandbox_executed": sandbox_runs,
        "model_calls": calls,
        "model_calls_attributed": call_summary["model_calls_attributed"],
        "model_calls_unattributed": call_summary["model_calls_unattributed"],
        "model_calls_method": call_summary["model_calls_method"],
        "input_tokens": tin,
        "output_tokens": tout,
        "wall_seconds": round(time.time() - started, 1),
        "tasks": results,
        "limitations": [
            "Synthetic EVAL_SYNTHETIC_ONLY fixture; not real admissions data.",
            "Provider usage is read from the run aggregate / request log; not a provider invoice.",
            "model_calls is the per-run request-log total (one end/error row per logical call); "
            "per-task attribution uses the research journal window and any gap is reported, not hidden.",
            "Production admission quality, real quota and data authorization remain out of scope.",
        ],
    }
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    path = out / f"research_eval_{stamp}.json"
    path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if k != "tasks"}, ensure_ascii=False, indent=2))
    print("EVIDENCE", path)
    return 0 if complete > 0 and failed + transport == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
