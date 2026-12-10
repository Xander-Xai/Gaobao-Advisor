"""SSE reliability: heartbeat, cancellation cleanup and per-process limit."""

from __future__ import annotations

import asyncio

import pytest

from server.routes import chat as chat_module


@pytest.fixture(autouse=True)
def _reset_sse_state():
    chat_module._sse_active = 0
    yield
    chat_module._sse_active = 0


@pytest.mark.asyncio
async def test_heartbeat_is_emitted_during_silence():
    async def source():
        await asyncio.sleep(0.05)
        yield 'data: {"type": "token", "content": "x"}\n\n'

    chat_module._sse_active = 1
    slot = chat_module._SseSlot()
    stream = chat_module._sse_with_heartbeat(source(), slot, interval=0.01)

    seen: list[str] = []
    for _ in range(20):
        item = await stream.__anext__()
        seen.append(item)
        if item.startswith("data: "):
            break
    else:  # pragma: no cover - defensive
        raise AssertionError("stream never produced the data frame")

    assert any(frame.startswith(": keepalive") for frame in seen)

    with pytest.raises(StopAsyncIteration):
        await stream.__anext__()

    assert slot._released is True
    assert chat_module._active_sse_connections() == 0


@pytest.mark.asyncio
async def test_cancellation_releases_slot_and_stops_producer():
    started = asyncio.Event()

    async def source():
        started.set()
        await asyncio.sleep(10)
        yield "never\n\n"

    chat_module._sse_active = 1
    slot = chat_module._SseSlot()
    stream = chat_module._sse_with_heartbeat(source(), slot, interval=0.01)

    # The first read yields a heartbeat while the producer sleeps.
    assert (await stream.__anext__()).startswith(": keepalive")
    await started.wait()

    await stream.aclose()
    assert slot._released is True
    assert chat_module._active_sse_connections() == 0


def test_per_process_stream_limit(monkeypatch):
    monkeypatch.setenv("SSE_MAX_ACTIVE_CONNECTIONS", "1")

    first = chat_module._acquire_sse_slot()
    assert first is not None
    assert chat_module._acquire_sse_slot() is None

    first.release()
    second = chat_module._acquire_sse_slot()
    assert second is not None
    second.release()

    assert chat_module._active_sse_connections() == 0


def test_slot_release_is_idempotent():
    chat_module._sse_active = 1
    slot = chat_module._SseSlot()
    slot.release()
    slot.release()
    assert chat_module._active_sse_connections() == 0
