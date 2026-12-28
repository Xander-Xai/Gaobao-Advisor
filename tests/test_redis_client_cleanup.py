"""Regression tests for per-call and failure-path Redis client cleanup (Ticket 04)."""

from __future__ import annotations

import sys
import types
from unittest.mock import patch

import pytest

from server import industrial_runtime
from server.admin import service, worker
from server.admin.limits import RedisSlidingWindowLimiter, SecurityBackendUnavailable
from server.services import llm_governor, rag_cache


class _FakeQueue:
    def __init__(self, *, ping: bool = True, ping_error: Exception | None = None) -> None:
        self.ping_result = ping
        self.ping_error = ping_error
        self.closed = 0
        self.enqueued: list[int] = []
        self.key = "gaobao:quality:jobs"
        self.url = "redis://localhost:6379/0"

    def ping(self) -> bool:
        if self.ping_error is not None:
            raise self.ping_error
        return self.ping_result

    def enqueue(self, job_id: int) -> None:
        self.enqueued.append(job_id)

    def dequeue(self, timeout: int = 2):
        return None

    def close(self) -> None:
        self.closed += 1


class _ClosingClient:
    def __init__(self, *, ping_error: Exception | None = None, eval_error: Exception | None = None) -> None:
        self.ping_error = ping_error
        self.eval_error = eval_error
        self.closed = 0

    def ping(self) -> bool:
        if self.ping_error is not None:
            raise self.ping_error
        return True

    def eval(self, *args, **kwargs):
        if self.eval_error is not None:
            raise self.eval_error
        return [1, 0]

    def close(self) -> None:
        self.closed += 1


def _fake_redis_module(client):
    return types.SimpleNamespace(Redis=types.SimpleNamespace(from_url=lambda *args, **kwargs: client))


def test_redis_ready_closes_per_call_queue(monkeypatch):
    queue = _FakeQueue(ping=True)
    monkeypatch.setattr("server.admin.queue.get_queue", lambda: queue)

    assert industrial_runtime.redis_ready() is True
    assert queue.closed == 1


def test_redis_ready_closes_per_call_queue_when_ping_fails(monkeypatch):
    queue = _FakeQueue(ping_error=ConnectionError("redis down"))
    monkeypatch.setattr("server.admin.queue.get_queue", lambda: queue)

    assert industrial_runtime.redis_ready() is False
    assert queue.closed == 1


def test_service_async_branch_closes_per_call_queue(monkeypatch, admin_factory):
    monkeypatch.setenv("QUALITY_TASK_MODE", "async")
    queue = _FakeQueue(ping=True)
    monkeypatch.setattr(service, "get_queue", lambda: queue)
    session = admin_factory()
    try:
        result = service.create_quality_job(
            session,
            filters={},
            idempotency_key="close-async-key-0001",
            actor="operator",
            role="operator",
            request_id="req-close-async",
            ip_hash=None,
        )
    finally:
        session.close()

    assert result["queue_state"] == "DISPATCHED"
    assert queue.closed == 1


def test_service_auto_branch_closes_per_call_queue(monkeypatch, admin_factory):
    monkeypatch.setenv("QUALITY_TASK_MODE", "auto")
    monkeypatch.setenv("APP_ENV", "development")
    queue = _FakeQueue(ping=True)
    monkeypatch.setattr(service, "get_queue", lambda: queue)
    session = admin_factory()
    try:
        result = service.create_quality_job(
            session,
            filters={},
            idempotency_key="close-auto-key-00001",
            actor="operator",
            role="operator",
            request_id="req-close-auto",
            ip_hash=None,
        )
    finally:
        session.close()

    assert result["queue_state"] == "DISPATCHED"
    assert queue.closed == 1


def test_service_system_status_closes_per_call_queue(monkeypatch, admin_factory):
    monkeypatch.setenv("QUALITY_TASK_MODE", "async")
    queue = _FakeQueue(ping=True)
    monkeypatch.setattr(service, "get_queue", lambda: queue)
    session = admin_factory()
    try:
        result = service.system_status(session)
    finally:
        session.close()

    assert result["queue_state"] == "READY"
    assert queue.closed == 1


def test_worker_run_forever_closes_queue_on_graceful_shutdown(monkeypatch):
    queue = _FakeQueue(ping=True)
    monkeypatch.setattr(worker, "get_queue", lambda: queue)
    monkeypatch.setattr(worker.signal, "signal", lambda *args: None)
    monkeypatch.setattr(
        worker,
        "recover_worker_state",
        lambda **kwargs: {"stale_running": 0, "orphaned_dispatched": 0},
    )
    monkeypatch.setattr(worker, "_worker_loop", lambda **kwargs: None)

    worker.run_forever(timeout=0)

    assert queue.closed == 1


def test_worker_run_once_closes_per_call_queue(monkeypatch):
    queue = _FakeQueue(ping=True)
    monkeypatch.setattr(worker, "get_queue", lambda: queue)
    monkeypatch.setattr(worker, "dispatch_outbox", lambda **kwargs: {"published": 0, "failed": 0, "skipped": 0})

    assert worker.run_once(timeout=0) == {"job_id": None, "status": "IDLE"}
    assert queue.closed == 1


def test_limits_connect_closes_client_on_ping_failure(monkeypatch):
    client = _ClosingClient(ping_error=ConnectionError("redis unreachable"))
    monkeypatch.setitem(sys.modules, "redis", _fake_redis_module(client))
    limiter = RedisSlidingWindowLimiter(url="redis://localhost:6379/0", limit=1, window_seconds=60)

    with pytest.raises(SecurityBackendUnavailable):
        limiter.check("client")

    assert limiter._client is None  # noqa: SLF001 - assert reference was released
    assert client.closed == 1


def test_limits_check_closes_client_on_eval_failure():
    client = _ClosingClient(eval_error=ConnectionError("connection reset"))
    limiter = RedisSlidingWindowLimiter(
        url="redis://localhost:6379/0",
        limit=1,
        window_seconds=60,
        client=client,
    )

    with pytest.raises(SecurityBackendUnavailable):
        limiter.check("client")

    assert limiter._client is None  # noqa: SLF001 - assert reference was released
    assert client.closed == 1


def test_llm_governor_connect_redis_closes_client_on_ping_failure(monkeypatch):
    client = _ClosingClient(ping_error=ConnectionError("redis unreachable"))
    monkeypatch.setitem(sys.modules, "redis", _fake_redis_module(client))
    monkeypatch.setenv("REDIS_URL", "redis://localhost:6379/0")
    monkeypatch.setenv("GAOBAO_LLM_GOVERNOR_BACKEND", "auto")

    connected, reason = llm_governor._connect_redis()  # noqa: SLF001 - direct failure path

    assert connected is None
    assert reason == "redis_unreachable"
    assert client.closed == 1


def test_rag_cache_closes_client_on_ping_failure():
    client = _ClosingClient(ping_error=ConnectionError("redis unreachable"))
    fake_module = types.SimpleNamespace(from_url=lambda *args, **kwargs: client)
    with (
        patch.object(rag_cache, "REDIS_AVAILABLE", True),
        patch.object(rag_cache, "redis", fake_module, create=True),
    ):
        cache = rag_cache.RagCache(redis_url="redis://localhost:6379/0")

    assert cache._redis is None  # noqa: SLF001 - assert reference was released
    assert client.closed == 1
