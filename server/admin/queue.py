"""Minimal Redis-backed queue for data-quality jobs.

Design notes:

* one queue, one job type — deliberately not a general-purpose broker;
* the database is the source of truth for job state; Redis only carries the
  job id;
* publishing is protected by a transactional outbox (see
  :func:`dispatch_outbox`), so a Redis outage cannot lose an accepted job;
* a missing ``REDIS_URL`` disables the queue instead of silently pretending a
  job was dispatched.
"""

from __future__ import annotations

import logging
import os
from typing import Any

logger = logging.getLogger(__name__)

DEFAULT_QUEUE_KEY = "gaobao:quality:jobs"

# A blocking ``BRPOP`` keeps the socket busy for the whole server-side wait.
# The client read timeout must be strictly larger than that wait, otherwise an
# idle queue is misreported as an outage. Keep a floor and a margin so the two
# values can never be equal (the v3.2.1 idle-loop defect).
DEFAULT_SOCKET_TIMEOUT_SECONDS = 5.0
SOCKET_TIMEOUT_MARGIN_SECONDS = 2.0


class QueueUnavailable(RuntimeError):
    """Redis is configured but unreachable, or the client is not installed."""


def _dequeue_failure_message(exc: Exception) -> str:
    """Distinguish a socket read timeout from a generic transport failure."""
    # redis-py's TimeoutError is a RedisError subclass rather than the builtin
    # TimeoutError, so match on the class name to avoid importing redis here.
    if any(cls.__name__ == "TimeoutError" for cls in type(exc).__mro__):
        return "Redis read timed out while blocking for a quality job"
    return "failed to read quality job"


class RedisQueue:
    def __init__(self, *, url: str | None = None, key: str | None = None, client: Any | None = None) -> None:
        self.url = url or os.getenv("REDIS_URL", "").strip()
        self.key = key or os.getenv("QUALITY_QUEUE_KEY", DEFAULT_QUEUE_KEY).strip() or DEFAULT_QUEUE_KEY
        self._client = client
        self._connected = client is not None
        self._socket_timeout: float | None = None

    def _connect(self, *, socket_timeout: float | None = None) -> Any:
        required = float(socket_timeout) if socket_timeout is not None else DEFAULT_SOCKET_TIMEOUT_SECONDS
        if self._client is not None:
            # An injected/custom client owns its own timeout policy; only a
            # client we built is re-created when a call needs a longer read.
            if self._socket_timeout is None or self._socket_timeout >= required:
                return self._client
            self.close()
        if not self.url:
            raise QueueUnavailable("REDIS_URL is not configured")
        try:
            import redis
        except ImportError as exc:  # pragma: no cover - dependency is optional
            raise QueueUnavailable("redis package is not installed") from exc
        client = None
        try:
            client = redis.Redis.from_url(
                self.url,
                decode_responses=True,
                socket_connect_timeout=1,
                socket_timeout=required,
            )
            client.ping()
        except Exception as exc:
            if client is not None:
                try:
                    client.close()
                except Exception:
                    pass
            raise QueueUnavailable("Redis is unreachable") from exc
        self._client = client
        self._socket_timeout = required
        self._connected = True
        return client

    def _drop_client_after_failure(self) -> None:
        """Release the pooled client before forgetting it.

        Setting ``_client = None`` without ``close()`` leaks the connection
        pool on repeated Redis failures. ``close`` is idempotent and best
        effort, so it is safe on every transport error path.
        """
        self.close()

    def ping(self) -> bool:
        try:
            self._connect().ping()
            return True
        except QueueUnavailable:
            return False
        except Exception:
            self._drop_client_after_failure()
            return False

    def enqueue(self, job_id: int) -> None:
        client = self._connect()
        try:
            client.lpush(self.key, str(job_id))
        except Exception as exc:
            self._drop_client_after_failure()
            raise QueueUnavailable("failed to enqueue quality job") from exc

    def dequeue(self, timeout: int = 2) -> int | None:
        # ``socket_timeout`` must exceed the server-side blocking window with a
        # margin. Otherwise an empty queue raises redis TimeoutError instead of
        # returning ``None`` and the worker logs a false outage every cycle.
        read_timeout = max(DEFAULT_SOCKET_TIMEOUT_SECONDS, float(timeout) + SOCKET_TIMEOUT_MARGIN_SECONDS)
        client = self._connect(socket_timeout=read_timeout)
        try:
            item = client.brpop(self.key, timeout=timeout)
        except Exception as exc:
            self._drop_client_after_failure()
            raise QueueUnavailable(_dequeue_failure_message(exc)) from exc
        if not item:
            # Normal idle: the server replied nil after the blocking window.
            logger.debug("quality queue empty after %ss blocking read", timeout)
            return None
        try:
            return int(item[1])
        except (TypeError, ValueError):
            logger.error("discarding malformed queue payload: %r", item)
            return None

    def depth(self) -> int:
        return int(self._connect().llen(self.key))

    def close(self) -> None:
        client = self._client
        self._client = None
        self._socket_timeout = None
        self._connected = False
        if client is not None:
            try:
                client.close()
            except Exception:
                pass


def get_queue() -> RedisQueue | None:
    """Return a queue when Redis is configured; otherwise ``None``."""
    if not os.getenv("REDIS_URL", "").strip():
        return None
    return RedisQueue()


def queue_state(queue: RedisQueue | None = None) -> str:
    if queue is None:
        return "DISABLED"
    return "READY" if queue.ping() else "UNAVAILABLE"


def dispatch_outbox(*, job_id: int | None = None, limit: int = 20, queue: RedisQueue | None = None) -> dict[str, int]:
    """Publish pending outbox rows, updating their delivery state.

    Safe to call from the API after commit and from the worker periodically.
    A failure leaves the outbox row ``PENDING`` with backoff instead of marking
    the job successful.
    """
    from db.database import SessionLocal
    from server.admin import repository

    active_queue = queue or get_queue()
    result = {"published": 0, "failed": 0, "skipped": 1 if active_queue is None else 0}
    if active_queue is None:
        return result

    session = SessionLocal()
    try:
        rows = repository.pending_outbox(session, limit=limit, job_id=job_id)
        if not rows:
            return result
        for row in rows:
            try:
                active_queue.enqueue(row.job_id)
            except QueueUnavailable as exc:
                repository.mark_outbox_failed(session, row.job_id, str(exc))
                result["failed"] += 1
            else:
                repository.mark_outbox_dispatched(session, row.job_id)
                result["published"] += 1
    finally:
        session.close()
    return result


def delete_queue(queue: RedisQueue) -> None:
    """Best-effort queue cleanup used by tests and demos."""
    try:
        queue._connect().delete(queue.key)  # noqa: SLF001 - intentional maintenance helper
    except Exception:
        pass
