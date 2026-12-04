"""Local fault-injection tests for the Catalog research read timeout boundary.

The boundary under test lives in ``server/agent/catalog_research_adapter.py``:

* ``_CATALOG_DEADLINE_SECONDS`` is a *cooperative* overall deadline. It is
  checked before each request, after the response head, once per body chunk,
  after the body completes, and once after the last request.
* Every request is issued with ``timeout=min(_IO_TIMEOUT_SECONDS, remaining)``.
  HTTPX applies that value separately to connect/read/write, so a single
  stalled socket operation is bounded by ``_IO_TIMEOUT_SECONDS``.
* DNS resolution and response-head processing are not covered by the
  cooperative deadline; they are only bounded by the per-request socket
  timeout.

Honest wall-clock bounds used below (with the shrunk test budgets):

* late headers / connection refused: one socket operation, so
  ``IO_TIMEOUT + SLACK`` (a refused connect is normally immediate).
* endless slow body: the cooperative check fires at the deadline, or the
  socket read timeout fires at most one ``IO_TIMEOUT`` later, so
  ``DEADLINE + IO_TIMEOUT + SLACK``.
* response after cancellation: the response is released a few milliseconds
  after the lease is lost, so ``IO_TIMEOUT + SLACK``.

All four faults are injected by a local raw-socket service on 127.0.0.1 with
an ephemeral port. No external network or external service is used.
"""

from __future__ import annotations

import gc
import json
import os
import socket
import threading
import time
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest

from server.agent import catalog_research_adapter as adapter
from server.agent.admissions_deepagents import ResearchScope
from server.agent.catalog_research_adapter import CatalogResearchError, read_catalog_history

SCOPE = ResearchScope((1, 2), 10, "示例省", "物理", "本科批", 2024, 2024)

# Shrunk budgets keep the suite fast. Shipped values are 10.0 and 2.0.
DEADLINE_SECONDS = 0.6
IO_TIMEOUT_SECONDS = 0.3
# Allowance for CI/scheduler noise on top of the modelled bounds.
SLACK_SECONDS = 1.0
THREAD_PREFIX = "catalog-fault-"


def _page(school_id: int) -> bytes:
    """A synthetic Catalog page matching the approved scope exactly."""
    items = []
    if school_id == 1:
        items.append(
            {
                "id": 1,
                "school_id": 1,
                "major_id": 10,
                "year": 2024,
                "province": "示例省",
                "subject_type": "物理",
                "batch": "本科批",
                "min_score": 600,
                "max_score": None,
                "min_rank": 2000,
                "synthetic": False,
            }
        )
    return json.dumps(
        {"items": items, "count": len(items), "total": len(items), "has_more": False, "next_cursor": None}
    ).encode()


def _request_school(request: bytes) -> int:
    method, target = request.decode("latin-1").split("\r\n", 1)[0].split(" ")[:2]
    assert method == "GET", method
    parts = urlsplit(target)
    assert parts.path == "/api/v1/catalog/admissions", parts.path
    return int(parse_qs(parts.query)["school_id"][0])


def _open_fd_count() -> int | None:
    try:
        return len(os.listdir("/proc/self/fd"))
    except OSError:
        return None


def _live_pool_connections(client: httpx.Client) -> list[object]:
    pool = getattr(getattr(client, "_transport", None), "_pool", None)
    if pool is None:
        return []
    connections = pool.connections
    if callable(connections):
        connections = connections()
    return [conn for conn in connections if not getattr(conn, "is_closed", lambda: True)()]


def _closed_port() -> int:
    """A 127.0.0.1 port with no listener bound to it."""
    probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    probe.bind(("127.0.0.1", 0))
    port = probe.getsockname()[1]
    probe.close()
    return port


class _FaultServer:
    """Raw-socket HTTP fault service on 127.0.0.1 with an ephemeral port."""

    def __init__(self, handler):
        self._handler = handler
        self._listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._listener.bind(("127.0.0.1", 0))
        self._listener.listen(16)
        self._listener.settimeout(0.05)
        self.port = self._listener.getsockname()[1]
        self.requests: list[int] = []
        self.responses_sent = 0
        self.release = threading.Event()
        self._stop = threading.Event()
        self._threads: list[threading.Thread] = []
        self._accept = threading.Thread(target=self._accept_loop, name=THREAD_PREFIX + "accept", daemon=True)
        self._accept.start()

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    def _accept_loop(self) -> None:
        while not self._stop.is_set():
            try:
                connection, _ = self._listener.accept()
            except TimeoutError:
                continue
            except OSError:
                return
            thread = threading.Thread(target=self._serve, args=(connection,), name=THREAD_PREFIX + "conn", daemon=True)
            self._threads.append(thread)
            thread.start()

    def _serve(self, connection: socket.socket) -> None:
        try:
            request = b""
            while b"\r\n\r\n" not in request:
                data = connection.recv(4096)
                if not data:
                    return
                request += data
            school = _request_school(request)
            self.requests.append(school)
            self._handler(self, connection, school)
        except OSError:
            # The client hung up on a deliberately late/oversized response.
            pass
        finally:
            try:
                connection.close()
            except OSError:
                pass

    def send_page(self, connection: socket.socket, school: int) -> None:
        body = _page(school)
        connection.sendall(
            b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: %d\r\n\r\n" % len(body)
        )
        # Record the head before the body so a client hangup mid-body does not
        # hide that the late response really was delivered.
        self.responses_sent += 1
        connection.sendall(body)

    def stop(self) -> None:
        self._stop.set()
        self.release.set()
        self._accept.join(timeout=2)
        assert not self._accept.is_alive()
        try:
            self._listener.close()
        except OSError:
            pass
        for thread in self._threads:
            thread.join(timeout=2)
        alive = [thread.name for thread in self._threads if thread.is_alive()]
        assert not alive, f"fault service threads still running: {alive}"

    def __enter__(self) -> _FaultServer:
        return self

    def __exit__(self, *_exc: object) -> bool:
        self.stop()
        return False


def _never_send_headers(service: _FaultServer, connection: socket.socket, _school: int) -> None:
    service.release.wait(5)


def _slow_body_forever(service: _FaultServer, connection: socket.socket, _school: int) -> None:
    connection.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nTransfer-Encoding: chunked\r\n\r\n")
    while not service.release.wait(0.02):
        connection.sendall(b"1\r\n \r\n")


def _response_after_release(service: _FaultServer, connection: socket.socket, school: int) -> None:
    service.release.wait(5)
    time.sleep(0.05)
    service.send_page(connection, school)


@pytest.fixture
def small_budgets(monkeypatch: pytest.MonkeyPatch):
    """Shrink the shared deadline and per-request timeout so the suite is fast."""
    monkeypatch.setattr(adapter, "_CATALOG_DEADLINE_SECONDS", DEADLINE_SECONDS)
    monkeypatch.setattr(adapter, "_IO_TIMEOUT_SECONDS", IO_TIMEOUT_SECONDS)


def _assert_pool_clean(client: httpx.Client) -> None:
    assert _live_pool_connections(client) == []


def _assert_no_thread_or_fd_leak(fd_before: int | None, threads_before: set[threading.Thread]) -> None:
    gc.collect()
    time.sleep(0.05)
    leftover = [
        thread.name
        for thread in threading.enumerate()
        if thread not in threads_before and (thread.name.startswith(THREAD_PREFIX) or thread.name == "canceller")
    ]
    assert leftover == []
    fd_after = _open_fd_count()
    if fd_before is not None and fd_after is not None:
        assert fd_after <= fd_before, (fd_before, fd_after)


def test_late_response_headers_fail_closed(small_budgets):
    """Fault (a): the response head never arrives; the read timeout fires."""
    fd_before = _open_fd_count()
    threads_before = set(threading.enumerate())
    with _FaultServer(_never_send_headers) as service:
        with httpx.Client(trust_env=False) as client:
            started = time.monotonic()
            result = "function returned"
            with pytest.raises(CatalogResearchError) as excinfo:
                result = read_catalog_history(client, service.base_url, SCOPE)
            elapsed = time.monotonic() - started
            assert type(excinfo.value) is CatalogResearchError
            assert result == "function returned"
            _assert_pool_clean(client)
    _assert_no_thread_or_fd_leak(fd_before, threads_before)
    assert service.requests == [1]
    # Only one socket read waits; local connect is immediate.
    assert elapsed <= IO_TIMEOUT_SECONDS + SLACK_SECONDS
    assert elapsed < DEADLINE_SECONDS + IO_TIMEOUT_SECONDS + SLACK_SECONDS


def test_endless_slow_chunked_body_stops_at_deadline(small_budgets):
    """Fault (b): a body that never ends is stopped by the cooperative deadline."""
    fd_before = _open_fd_count()
    threads_before = set(threading.enumerate())
    with _FaultServer(_slow_body_forever) as service:
        with httpx.Client(trust_env=False) as client:
            started = time.monotonic()
            result = "function returned"
            with pytest.raises(CatalogResearchError) as excinfo:
                result = read_catalog_history(client, service.base_url, SCOPE)
            elapsed = time.monotonic() - started
            assert type(excinfo.value) is CatalogResearchError
            assert "deadline" in str(excinfo.value)
            assert result == "function returned"
            _assert_pool_clean(client)
    _assert_no_thread_or_fd_leak(fd_before, threads_before)
    assert service.requests == [1]
    # Cooperative check at the deadline, or a stalled read at most one
    # per-request timeout later.
    assert elapsed <= DEADLINE_SECONDS + IO_TIMEOUT_SECONDS + SLACK_SECONDS


def test_connection_refused_fails_closed(small_budgets):
    """Fault (c): the Catalog origin refuses the connection."""
    fd_before = _open_fd_count()
    threads_before = set(threading.enumerate())
    with httpx.Client(trust_env=False) as client:
        started = time.monotonic()
        result = "function returned"
        with pytest.raises(CatalogResearchError) as excinfo:
            result = read_catalog_history(client, f"http://127.0.0.1:{_closed_port()}", SCOPE)
        elapsed = time.monotonic() - started
        assert type(excinfo.value) is CatalogResearchError
        assert result == "function returned"
        _assert_pool_clean(client)
    _assert_no_thread_or_fd_leak(fd_before, threads_before)
    # A local refused connect is immediate; the cap is one connect timeout.
    assert elapsed <= IO_TIMEOUT_SECONDS + SLACK_SECONDS


def test_response_after_cancellation_never_yields_rows(small_budgets):
    """Fault (d): the response arrives only after the lease was cancelled."""
    cancelled = threading.Event()
    fd_before = _open_fd_count()
    threads_before = set(threading.enumerate())

    def guard() -> None:
        if cancelled.is_set():
            raise CatalogResearchError("Catalog lease cancelled")

    def canceller(service: _FaultServer) -> None:
        while not service.requests:
            time.sleep(0.005)
        # Cancellation is visible before the response head is written.
        cancelled.set()
        service.release.set()

    with _FaultServer(_response_after_release) as service:
        watcher = threading.Thread(target=canceller, args=(service,), name="canceller", daemon=True)
        watcher.start()
        with httpx.Client(trust_env=False) as client:
            started = time.monotonic()
            result = "function returned"
            error: CatalogResearchError | None = None
            try:
                result = read_catalog_history(client, service.base_url, SCOPE, lease_guard=guard)
            except CatalogResearchError as exc:
                error = exc
            elapsed = time.monotonic() - started
            assert error is not None
            assert type(error) is CatalogResearchError
            assert "cancel" in str(error)
            # No rows leaked: the call raised instead of returning the page.
            assert result == "function returned"
            _assert_pool_clean(client)
        watcher.join(timeout=2)
        assert not watcher.is_alive()
    _assert_no_thread_or_fd_leak(fd_before, threads_before)
    assert service.requests == [1]
    # The late response head was really written only after cancellation.
    assert service.responses_sent >= 1
    assert elapsed <= IO_TIMEOUT_SECONDS + SLACK_SECONDS
