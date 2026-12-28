"""Bounded in-process supervisor for approved managed research runs.

The supervisor never creates tasks, never invokes a model itself and never
bypasses the journal lease. It is the normal-entry Worker that turns an
approved, immutable TaskRun into the existing trusted execution path.
"""

from __future__ import annotations

import asyncio
import logging
import os
from asyncio import TimeoutError as AsyncioTimeoutError

from server.agent.admissions_research_taskrun import (
    configured_dataset,
    execute_approved,
    open_configured_journal,
)
from server.agent.research_capability import research_execution_readiness

logger = logging.getLogger(__name__)

_task: asyncio.Task | None = None
_stop: asyncio.Event | None = None


def worker_enabled() -> bool:
    return (
        os.getenv("ADMISSIONS_RESEARCH_WORKER_ENABLED", "true").strip().lower() == "true"
        and research_execution_readiness().enabled
    )


def poll_once(*, execute=execute_approved) -> list[str]:
    """Claim and execute 1 to 3 approved runs per poll (ADMISSIONS_RESEARCH_WORKER_BATCH)."""
    if not worker_enabled():
        return []
    journal = open_configured_journal()
    batch = os.getenv("ADMISSIONS_RESEARCH_WORKER_BATCH", "1")
    try:
        limit = max(1, min(3, int(batch)))
    except ValueError:
        limit = 1
    candidates = journal.approved_candidates(
        configured_dataset(),
        os.environ["ADMISSIONS_RESEARCH_MODEL_ID"],
        os.environ["ADMISSIONS_RESEARCH_IMAGE_ID"],
    )
    from db.database import get_session

    executed: list[str] = []
    for run_id in candidates[:limit]:
        try:
            result = execute(journal, run_id, configured_dataset(), get_session)
            executed.append(run_id)
            logger.info("Research run %s finished: %s", run_id, result.get("status"))
        except Exception:
            logger.exception("Research run %s could not be executed", run_id)
    return executed


async def _loop() -> None:
    assert _stop is not None
    interval = 5.0
    while not _stop.is_set():
        try:
            await asyncio.to_thread(poll_once)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Research supervisor poll failed")
        try:
            await asyncio.wait_for(_stop.wait(), timeout=interval)
        except AsyncioTimeoutError:
            pass


async def start() -> None:
    global _task, _stop
    if _task is not None or not worker_enabled():
        return
    _stop = asyncio.Event()
    _task = asyncio.create_task(_loop())
    logger.info("Managed research supervisor started")


async def stop() -> None:
    global _task, _stop
    if _task is not None:
        if _stop is not None:
            _stop.set()
        try:
            await asyncio.wait_for(_task, timeout=10)
        except AsyncioTimeoutError:
            _task.cancel()
            try:
                await _task
            except asyncio.CancelledError:
                pass
        except asyncio.CancelledError:
            pass
    _task = None
    _stop = None
