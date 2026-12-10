"""Regression tests for the quality-queue idle false-outage defect.

The v3.2.1 worker built its Redis client with ``socket_timeout=2`` while the
default blocking ``BRPOP`` also waited ``timeout=2``. An idle queue therefore
raised ``redis.exceptions.TimeoutError`` and was logged as ``QueueUnavailable``
every cycle. The client read timeout must stay strictly above the blocking
window. These tests pin that invariant without requiring a live Redis.
"""

from __future__ import annotations

from server.admin.queue import QueueUnavailable, RedisQueue


class _FakeClient:
    def __init__(self, *, item=None, exc: Exception | None = None) -> None:
        self.item = item
        self.exc = exc
        self.brpop_calls: list[tuple[str, int]] = []

    def ping(self) -> bool:
        return True

    def brpop(self, key: str, timeout: int = 0):
        self.brpop_calls.append((key, timeout))
        if self.exc is not None:
            raise self.exc
        return self.item


def _patch_from_url(monkeypatch, client):
    import sys
    import types

    captured: dict = {}
    fake_module = types.ModuleType("redis")

    class _Redis:
        @staticmethod
        def from_url(url, **kwargs):
            captured.update(kwargs)
            return client

    fake_module.Redis = _Redis
    # Inject a stub so this unit test does not require the optional redis
    # package (which is not installed in the core test environment).
    monkeypatch.setitem(sys.modules, "redis", fake_module)
    return captured


def test_dequeue_socket_timeout_is_larger_than_blocking_timeout(monkeypatch):
    captured = _patch_from_url(monkeypatch, _FakeClient(item=None))

    queue = RedisQueue(url="redis://localhost:6379/0", key="gaobao:test:idle")
    assert queue.dequeue(timeout=2) is None

    assert captured["socket_timeout"] > 2


def test_dequeue_large_blocking_timeout_still_widens_socket_timeout(monkeypatch):
    captured = _patch_from_url(monkeypatch, _FakeClient(item=None))

    queue = RedisQueue(url="redis://localhost:6379/0", key="gaobao:test:long")
    assert queue.dequeue(timeout=10) is None

    assert captured["socket_timeout"] > 10


def test_idle_queue_returns_none_not_unavailable(monkeypatch):
    _patch_from_url(monkeypatch, _FakeClient(item=None))
    queue = RedisQueue(url="redis://localhost:6379/0", key="gaobao:test:empty")
    assert queue.dequeue() is None


def test_real_read_timeout_still_surfaces_as_unavailable(monkeypatch):
    read_timeout_error = type("TimeoutError", (Exception,), {})

    _patch_from_url(monkeypatch, _FakeClient(exc=read_timeout_error("read timed out")))
    queue = RedisQueue(url="redis://localhost:6379/0", key="gaobao:test:timeout")
    try:
        queue.dequeue(timeout=2)
    except QueueUnavailable as exc:
        assert "timed out" in str(exc)
    else:  # pragma: no cover - the timeout must not be swallowed
        raise AssertionError("a real read timeout must not be treated as idle")


def test_transport_failure_closes_pooled_client(monkeypatch):
    """A failed call must close the pooled client, not just drop the reference."""
    import pytest

    closed = {"count": 0}
    client = _FakeClient(exc=RuntimeError("connection reset"))
    client.close = lambda: closed.__setitem__("count", closed["count"] + 1)
    _patch_from_url(monkeypatch, client)

    queue = RedisQueue(url="redis://localhost:6379/0", key="gaobao:test:close")
    with pytest.raises(QueueUnavailable):
        queue.dequeue(timeout=2)

    assert queue._client is None  # noqa: SLF001 - assert resource was released
    assert closed["count"] == 1


def test_ping_failure_closes_pooled_client(monkeypatch):
    """A failed ping uses the same close-on-failure path."""

    def _boom():
        raise RuntimeError("ping failed")

    closed = {"count": 0}
    client = _FakeClient(item=None)
    client.ping = _boom
    client.close = lambda: closed.__setitem__("count", closed["count"] + 1)
    _patch_from_url(monkeypatch, client)

    queue = RedisQueue(url="redis://localhost:6379/0", key="gaobao:test:ping")
    assert queue.ping() is False
    assert queue._client is None  # noqa: SLF001
    assert closed["count"] == 1
