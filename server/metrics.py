"""
Prometheus Metrics Exporter for FastAPI.

Exposes application metrics at /metrics endpoint for Prometheus scraping.

Metrics exposed:
- http_requests_total: Total HTTP requests (counter)
- http_request_duration_seconds: Request duration histogram
- llm_api_calls_total: LLM API calls (counter)
- llm_api_errors_total: LLM API errors (counter)
- db_connection_errors_total: Database connection errors (counter)
- rag_cache_hits_total: RAG cache hits (counter)
- rag_cache_misses_total: RAG cache misses (counter)

Usage:
    from server.metrics import metrics_app
    app.mount("/metrics", metrics_app)
"""

from __future__ import annotations

import datetime
import logging
import os
import sqlite3
import stat
import time
from contextlib import closing
from pathlib import Path
from urllib.parse import quote

from fastapi import FastAPI, Request
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest
from starlette.responses import Response

# ── Metrics Definitions ────────────────────────────────────

# HTTP request metrics
HTTP_REQUESTS = Counter("http_requests_total", "Total HTTP requests", ["method", "endpoint", "status"])

# Chat routing metrics: the seven-path classifier is observable per turn so a
# path label is not silently computed and discarded.
CHAT_ROUTE = Counter(
    "chat_route_total",
    "Chat turns by effective request-routing path",
    ["path"],
)

CHAT_ROUTE_SOURCE = Counter(
    "chat_route_source_total",
    "Chat routing decisions by source",
    ["source"],
)

HTTP_REQUEST_DURATION = Histogram(
    "http_request_duration_seconds",
    "HTTP request duration in seconds",
    ["method", "endpoint"],
    buckets=[0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0],
)

# LLM API metrics
LLM_API_CALLS = Counter("llm_api_calls_total", "Total LLM API calls", ["model", "provider"])

# Shared LLM resource governor metrics
LLM_GOVERNOR_REQUESTS = Counter(
    "llm_governor_requests_total",
    "LLM admission decisions by provider/decision/detail",
    ["provider", "decision", "detail"],
)
LLM_GOVERNOR_REJECTED = Counter(
    "llm_governor_rejected_total",
    "LLM admission refusals by provider/reason",
    ["provider", "reason"],
)
LLM_GOVERNOR_CONCURRENCY = Gauge(
    "llm_governor_concurrency",
    "Observed in-flight LLM leases by provider",
    ["provider"],
)
LLM_GOVERNOR_QUOTA_VIOLATIONS = Counter(
    "llm_governor_quota_violations_total",
    "Observed admissions that broke the configured quota (should stay 0)",
    ["provider"],
)
LLM_GOVERNOR_BACKEND_ERRORS = Counter(
    "llm_governor_backend_errors_total",
    "Governor backend failures (e.g. Redis unavailable) by backend",
    ["backend"],
)
LLM_API_ERRORS = Counter("llm_api_errors_total", "Total LLM API errors", ["model", "provider", "error_type"])

LLM_PROVIDER_429 = Counter(
    "llm_provider_429_total",
    "Provider 429 responses observed by the bounded retry loop",
    ["model", "provider"],
)

LLM_RETRIES = Counter(
    "llm_retry_total",
    "Bounded LLM retries by observed HTTP status",
    ["model", "provider", "status"],
)

LLM_RETRY_AFTER_HONORED = Counter(
    "llm_retry_after_honored_total",
    "Retries that used a provider Retry-After or rate-limit reset hint",
    ["model", "provider"],
)

# Provider-reported usage. `source` distinguishes reported provider usage from
# a local estimate; `actual_billing` is never inferred here.
LLM_USAGE_CALLS = Counter(
    "llm_usage_calls_total",
    "LLM calls with a usage observation, by provider-report source",
    ["model", "provider", "kind", "usage_source"],
)

LLM_USAGE_TOKENS = Counter(
    "llm_usage_tokens_total",
    "Provider-reported or estimated tokens by direction",
    ["model", "provider", "kind", "direction", "source"],
)

LLM_USAGE_CACHED_TOKENS = Counter(
    "llm_usage_cached_tokens_total",
    "Provider-reported prompt-cache hit tokens",
    ["model", "provider", "kind"],
)

LLM_USAGE_LATENCY = Histogram(
    "llm_usage_latency_seconds",
    "Observed LLM call latency for usage-bearing calls",
    ["model", "provider", "kind"],
    buckets=[0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0, 30.0, 60.0],
)

LLM_ESTIMATED_COST = Counter(
    "llm_estimated_cost_cny_total",
    "Locally estimated LLM cost in CNY (never an actual bill)",
    ["model", "provider", "kind"],
)

# Database metrics
DB_CONNECTION_ERRORS = Counter("db_connection_errors_total", "Total database connection errors")

# RAG cache metrics
RAG_CACHE_HITS = Counter("rag_cache_hits_total", "Total RAG cache hits")

RAG_CACHE_MISSES = Counter("rag_cache_misses_total", "Total RAG cache misses")

# === Quality Metrics ===

QUALITY_ANTI_PATTERN_HITS = Counter(
    "quality_anti_pattern_hits_total",
    "Anti-pattern hits by pattern type and severity",
    ["pattern_type", "severity"],
)

QUALITY_REWRITE = Counter(
    "quality_rewrite_total",
    "Low-quality rewrite triggers by reason",
    ["reason"],
)

QUALITY_JUDGE_SCORE = Gauge(
    "quality_judge_score",
    "LLM judge quality score by dimension",
    ["dimension"],
)

QUALITY_HALLUCINATION_DETECTED = Counter(
    "quality_hallucination_detected_total",
    "Hallucination detections by type",
    ["hallucination_type"],
)

# The satisfaction gauge alone is not actionable: an empty feedback table would
# read 0.0 and page forever. The sample size lets the alert require evidence.
QUALITY_USER_SATISFACTION = Gauge(
    "quality_user_satisfaction",
    "User satisfaction rate (thumbs up / total)",
)
QUALITY_USER_SATISFACTION_SAMPLES = Gauge(
    "quality_user_satisfaction_sample_size",
    "Number of explicit feedback rows backing quality_user_satisfaction",
)

_SATISFACTION_WINDOW_HOURS = 24
_SATISFACTION_ROW_LIMIT = 5000


def _metric_endpoint(request: Request) -> str:
    """Use the trusted FastAPI route template, never a raw identifier path.

    In middleware the router may not have set scope["route"] yet. Group those
    requests by a finite application prefix instead of admitting path values
    that may contain run IDs, arbitrary strings or student information.
    """
    route = request.scope.get("route")
    template = getattr(route, "path", None)
    if isinstance(template, str) and template.startswith("/") and len(template) <= 160:
        return template
    path = request.scope.get("path", "")
    if path.startswith("/api/v1/admin/agent-"):
        return "/api/v1/admin/agent-*"
    if path.startswith("/api/v1/admin/"):
        return "/api/v1/admin/*"
    for prefix in ("/api/v1/chat", "/api/v1/data", "/api/v1/profile", "/api/v1/knowledge", "/api/v1/health"):
        if path == prefix or path.startswith(prefix + "/"):
            return prefix + "/*"
    return "other"


# A short-lived Worker cannot export its in-memory counter through FastAPI.
# Keep a separate durable snapshot gauge from its isolated SQLite TaskRun journal.
AGENT_TASKRUN_STORED = Gauge(
    "agent_taskrun_stored_jobs",
    "Current synthetic TaskRun journal rows by finite engine/status",
    ["engine", "status"],
)
_TASKRUN_ENGINES = ("deterministic", "portfolio", "deepagents")
_TASKRUN_STATES = ("PENDING_APPROVAL", "APPROVED", "RUNNING", "SUCCEEDED", "NEEDS_REVIEW", "FAILED", "CANCELLED")


AGENT_TASKRUN_SNAPSHOT_AVAILABLE = Gauge(
    "agent_taskrun_snapshot_available", "Whether the current synthetic journal snapshot was collected"
)

# The authorized-research journal is the production agent engine's durable
# state (Deep Agents). It is deliberately separate from the synthetic journal:
# the synthetic one stays gated to non-production experiments, while this one
# must stay observable in production so a stuck or failed research run is
# visible to operators.
AGENT_RESEARCH_STORED = Gauge(
    "agent_research_stored_jobs",
    "Current authorized research journal rows by finite state",
    ["state"],
)
AGENT_RESEARCH_SNAPSHOT_AVAILABLE = Gauge(
    "agent_research_snapshot_available", "Whether the authorized research journal snapshot was collected"
)
_RESEARCH_STATES = (
    "PENDING_APPROVAL",
    "APPROVED",
    "RUNNING",
    "SUCCEEDED",
    "NEEDS_REVIEW",
    "FAILED",
    "CANCELLED",
    "EXPIRED",
)


def _refresh_synthetic_taskrun_metrics() -> None:
    """Read only current counts; never expose stale rows on collection failure."""
    AGENT_TASKRUN_SNAPSHOT_AVAILABLE.set(0)
    AGENT_TASKRUN_STORED.clear()
    if os.getenv("ENABLE_SYNTHETIC_AGENT_EXPERIMENT", "").lower() != "true":
        return
    if os.getenv("APP_ENV", "").lower() not in {"development", "dev", "test", "testing", "local"}:
        return
    location = os.getenv("SYNTHETIC_TASKRUN_JOURNAL", "")
    if not location or not Path(location).is_absolute() or Path(location).is_symlink():
        return
    if not Path(location).is_file():
        return
    try:
        address = "file:" + quote(str(Path(location).resolve()), safe="/") + "?mode=ro"
        with closing(sqlite3.connect(address, uri=True, timeout=0.2)) as conn:
            rows = conn.execute(
                "SELECT engine, status, COUNT(*) FROM synthetic_task_runs GROUP BY engine, status"
            ).fetchall()
    except (sqlite3.Error, OSError):
        return  # Collector failure must not reveal file paths or break /metrics.
    counts = {(engine, state): 0 for engine in _TASKRUN_ENGINES for state in _TASKRUN_STATES}
    for engine, state, count in rows:
        if (engine, state) not in counts:
            return  # Unexpected journal schema/state: report unavailable, not partial success.
        counts[(engine, state)] = count
    for (engine, state), count in counts.items():
        AGENT_TASKRUN_STORED.labels(engine=engine, status=state).set(count)
    AGENT_TASKRUN_SNAPSHOT_AVAILABLE.set(1)


def _refresh_research_journal_metrics() -> None:
    """Count authorized research runs by state; never expose partial success."""
    AGENT_RESEARCH_SNAPSHOT_AVAILABLE.set(0)
    AGENT_RESEARCH_STORED.clear()
    location = os.getenv("ADMISSIONS_RESEARCH_JOURNAL", "").strip()
    if not location:
        return
    path = Path(location)
    if not path.is_absolute() or path.is_symlink() or not path.is_file():
        return
    try:
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_mode & 0o077 or info.st_uid != os.getuid() or info.st_nlink != 1:
            return
        address = "file:" + quote(str(path.resolve()), safe="/") + "?mode=ro"
        with closing(sqlite3.connect(address, uri=True, timeout=0.2)) as conn:
            rows = conn.execute("SELECT state, COUNT(*) FROM authorized_research_runs GROUP BY state").fetchall()
    except (sqlite3.Error, OSError):
        return  # Collector failure must not reveal file paths or break /metrics.
    counts = {state: 0 for state in _RESEARCH_STATES}
    for state, count in rows:
        if state not in counts:
            return  # Unexpected schema/state: report unavailable, not partial success.
        counts[state] = count
    for state, count in counts.items():
        AGENT_RESEARCH_STORED.labels(state=state).set(count)
    AGENT_RESEARCH_SNAPSHOT_AVAILABLE.set(1)


def _refresh_user_satisfaction_metrics() -> None:
    """Derive satisfaction from explicit feedback rows, fail closed on errors.

    The previous implementation declared ``quality_user_satisfaction`` and never
    set it, so the alert could either never fire or (once a producer existed)
    page on an empty table. The sample-size gauge makes the value auditable:
    a satisfaction value is only published when it is backed by real rows.
    """
    QUALITY_USER_SATISFACTION_SAMPLES.set(0)
    try:
        from sqlalchemy import text

        from db.database import SessionLocal

        since = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=_SATISFACTION_WINDOW_HOURS)
        db = SessionLocal()
        try:
            rows = db.execute(
                text("SELECT rating FROM feedbacks WHERE created_at >= :since LIMIT :limit"),
                {"since": since, "limit": _SATISFACTION_ROW_LIMIT},
            ).fetchall()
        finally:
            db.close()
    except Exception:  # pragma: no cover - collector must never break /metrics
        logging.getLogger(__name__).debug("satisfaction collector unavailable", exc_info=True)
        return
    if not rows:
        return
    helpful = sum(1 for row in rows if str(row[0]).strip().lower() == "helpful")
    total = len(rows)
    QUALITY_USER_SATISFACTION.set(helpful / total)
    QUALITY_USER_SATISFACTION_SAMPLES.set(total)


# ── Middleware for Automatic Metrics Collection ────────────


async def metrics_middleware(request: Request, call_next):
    """Middleware to automatically collect HTTP metrics."""
    start_time = time.monotonic()
    method = (
        request.method if request.method in {"GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"} else "OTHER"
    )

    try:
        response = await call_next(request)

        # Record metrics
        duration = time.monotonic() - start_time
        endpoint = _metric_endpoint(request)
        HTTP_REQUESTS.labels(method=method, endpoint=endpoint, status=response.status_code).inc()

        HTTP_REQUEST_DURATION.labels(method=method, endpoint=endpoint).observe(duration)

        return response

    except Exception:
        # Record error metrics
        duration = time.monotonic() - start_time
        endpoint = _metric_endpoint(request)
        HTTP_REQUESTS.labels(method=method, endpoint=endpoint, status=500).inc()

        HTTP_REQUEST_DURATION.labels(method=method, endpoint=endpoint).observe(duration)

        raise


# ── Metrics Endpoint ──────────────────────────────────────


metrics_app = FastAPI()


@metrics_app.get("/")
async def metrics():
    """Expose Prometheus metrics."""
    _refresh_synthetic_taskrun_metrics()
    _refresh_research_journal_metrics()
    _refresh_user_satisfaction_metrics()
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)


# ── Helper Functions ──────────────────────────────────────


def record_chat_route(path: str) -> None:
    """Record the effective chat routing path for one turn."""
    CHAT_ROUTE.labels(path=path or "UNKNOWN").inc()


def record_chat_route_source(source: str) -> None:
    """Record which routing layer produced the turn decision."""
    CHAT_ROUTE_SOURCE.labels(source=source or "UNKNOWN").inc()


def record_governor_decision(provider: str, decision: str, detail: str = "") -> None:
    """Record one LLM admission decision without conflating it with usage."""
    provider = provider or "unknown"
    detail = detail or "unknown"
    LLM_GOVERNOR_REQUESTS.labels(provider=provider, decision=decision, detail=detail).inc()
    if decision == "rejected":
        LLM_GOVERNOR_REJECTED.labels(provider=provider, reason=detail).inc()
    elif decision == "backend_error":
        LLM_GOVERNOR_BACKEND_ERRORS.labels(backend=detail).inc()


def record_llm_call(model: str, provider: str, success: bool = True, error_type: str | None = None):
    """Record LLM API call metrics."""
    LLM_API_CALLS.labels(model=model, provider=provider).inc()

    if not success and error_type:
        LLM_API_ERRORS.labels(model=model, provider=provider, error_type=error_type).inc()


def record_llm_retry(model: str, provider: str, status: int | str, *, retry_after_used: bool = False) -> None:
    """Record one bounded retry and whether a provider hint drove the delay."""
    LLM_RETRIES.labels(model=model or "unknown", provider=provider or "unknown", status=str(status)).inc()
    if status == 429:
        LLM_PROVIDER_429.labels(model=model or "unknown", provider=provider or "unknown").inc()
    if retry_after_used:
        LLM_RETRY_AFTER_HONORED.labels(model=model or "unknown", provider=provider or "unknown").inc()


def record_llm_usage(
    *,
    model: str,
    provider: str,
    kind: str,
    usage_source: str,
    input_tokens: int | None = None,
    output_tokens: int | None = None,
    cached_tokens: int | None = None,
    latency_seconds: float | None = None,
    estimated_cost_cny: float | None = None,
    calls: int = 1,
) -> None:
    """Record provider usage without conflating it with an actual invoice.

    ``usage_source`` is ``provider`` for SDK-reported usage and ``estimated``
    when a caller had to bound a request locally. ``estimated_cost_cny`` is a
    local estimate under an operator-supplied rate card; an actual bill is not
    represented by any metric.
    """
    LLM_USAGE_CALLS.labels(model=model, provider=provider, kind=kind, usage_source=usage_source).inc(max(1, calls))
    if input_tokens is not None and input_tokens >= 0:
        LLM_USAGE_TOKENS.labels(model=model, provider=provider, kind=kind, direction="input", source=usage_source).inc(
            input_tokens
        )
    if output_tokens is not None and output_tokens >= 0:
        LLM_USAGE_TOKENS.labels(model=model, provider=provider, kind=kind, direction="output", source=usage_source).inc(
            output_tokens
        )
    if cached_tokens is not None and cached_tokens >= 0:
        LLM_USAGE_CACHED_TOKENS.labels(model=model, provider=provider, kind=kind).inc(cached_tokens)
    if latency_seconds is not None and latency_seconds >= 0:
        LLM_USAGE_LATENCY.labels(model=model, provider=provider, kind=kind).observe(latency_seconds)
    if estimated_cost_cny is not None and estimated_cost_cny >= 0:
        LLM_ESTIMATED_COST.labels(model=model, provider=provider, kind=kind).inc(estimated_cost_cny)


def record_db_error():
    """Record database connection error."""
    DB_CONNECTION_ERRORS.inc()


def record_cache_hit():
    """Record RAG cache hit."""
    RAG_CACHE_HITS.inc()


def record_cache_miss():
    """Record RAG cache miss."""
    RAG_CACHE_MISSES.inc()


def record_anti_pattern_hit(pattern_type: str, severity: str = "warn"):
    """Record an anti-pattern detection hit."""
    QUALITY_ANTI_PATTERN_HITS.labels(pattern_type=pattern_type, severity=severity).inc()


def record_quality_rewrite(reason: str = "low_score"):
    """Record a low-quality rewrite trigger."""
    QUALITY_REWRITE.labels(reason=reason).inc()


def record_judge_score(dimension: str, score: float):
    """Record an LLM judge quality score for a dimension."""
    QUALITY_JUDGE_SCORE.labels(dimension=dimension).set(score)


def record_hallucination(hallucination_type: str):
    """Record a hallucination detection event."""
    QUALITY_HALLUCINATION_DETECTED.labels(hallucination_type=hallucination_type).inc()


# === Admin operations ===

ADMIN_QUALITY_JOBS = Counter(
    "admin_quality_jobs_total",
    "Data-quality jobs by terminal state and execution mode",
    ["status", "execution_mode"],
)

ADMIN_QUEUE_UNAVAILABLE = Counter(
    "admin_quality_queue_unavailable_total",
    "Quality-job publishes that could not reach Redis",
)

ADMIN_WORKER_RECOVERY_RUNS = Counter(
    "admin_worker_recovery_runs_total",
    "Worker recovery scans by outcome",
    ["outcome"],
)

ADMIN_WORKER_RECOVERY_JOBS = Counter(
    "admin_worker_recovery_jobs_total",
    "Jobs recovered by recovery kind",
    ["kind"],
)

ADMIN_WORKER_RECOVERY_DURATION = Histogram(
    "admin_worker_recovery_duration_seconds",
    "Worker recovery scan duration",
    ["kind"],
    buckets=[0.01, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0],
)


def record_admin_job_finished(status: str, execution_mode: str) -> None:
    ADMIN_QUALITY_JOBS.labels(status=status, execution_mode=execution_mode or "unknown").inc()


def record_admin_queue_unavailable() -> None:
    ADMIN_QUEUE_UNAVAILABLE.inc()


def record_admin_worker_recovery(
    kind: str,
    recovered: int,
    duration_seconds: float,
    *,
    failed: bool = False,
) -> None:
    ADMIN_WORKER_RECOVERY_RUNS.labels(outcome="failed" if failed else "ok").inc()
    ADMIN_WORKER_RECOVERY_JOBS.labels(kind=kind).inc(max(0, recovered))
    ADMIN_WORKER_RECOVERY_DURATION.labels(kind=kind).observe(max(0.0, duration_seconds))
