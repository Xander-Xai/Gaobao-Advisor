"""Regression tests for low-risk P2 engineering hygiene fixes.

Covers:
1. Logging warning (instead of silent pass) when SoulQueryEngine fails in
   server.graph.nodes.question.question_generate_node.
2. Logging warning (instead of silent pass) when KbRetriever.search fails in
   quality.knowledge_loader.load_contextual_knowledge.
3. Cleanly awaiting the cancelled background task on shutdown timeout in
   server.agent.research_supervisor.stop.
"""

from __future__ import annotations

import asyncio
import logging

import pytest


def test_question_generate_logs_warning_on_soul_failure(monkeypatch, caplog):
    from server.graph.nodes import question as question_mod

    def _boom(_session_id: str):
        raise RuntimeError("profile store unavailable")

    monkeypatch.setattr(question_mod, "load_profile", _boom)

    with caplog.at_level(logging.WARNING, logger="server.graph.nodes.question"):
        result = question_mod.question_generate_node(
            {
                "session_id": "sess-1",
                "scene": "gaokao",
                "missing_fields": ["province"],
                "slots": {},
                "trace": [],
            }
        )

    assert "请问您是哪个省的考生呢？" in result["reply"]
    assert any(
        record.levelno >= logging.WARNING and "profile store unavailable" in record.getMessage()
        for record in caplog.records
    )


def test_knowledge_loader_logs_warning_on_retriever_failure(caplog):
    from quality.knowledge_loader import load_contextual_knowledge

    class FailingRetriever:
        def search(self, _query: str, _slots: dict):
            raise RuntimeError("retriever timeout")

    with caplog.at_level(logging.WARNING, logger="quality.knowledge_loader"):
        load_contextual_knowledge("高考填报志愿", slots={}, kb_retriever=FailingRetriever())

    assert any(
        record.levelno >= logging.WARNING and "retriever timeout" in record.getMessage() for record in caplog.records
    )


@pytest.mark.asyncio
async def test_research_supervisor_stop_awaits_cancelled_task(monkeypatch):
    from server.agent import research_supervisor

    cancelled = asyncio.Event()
    cleanup_finished = asyncio.Event()

    async def _hanging_loop() -> None:
        try:
            await asyncio.sleep(60)
        except asyncio.CancelledError:
            cancelled.set()
            await asyncio.sleep(0)
            cleanup_finished.set()
            raise

    task = asyncio.create_task(_hanging_loop())
    await asyncio.sleep(0)

    real_wait_for = asyncio.wait_for

    async def _immediate_timeout(awaitable, timeout):
        raise asyncio.TimeoutError

    monkeypatch.setattr(research_supervisor, "_task", task)
    monkeypatch.setattr(research_supervisor, "_stop", asyncio.Event())
    monkeypatch.setattr(asyncio, "wait_for", _immediate_timeout)

    await research_supervisor.stop()

    monkeypatch.setattr(asyncio, "wait_for", real_wait_for)

    assert cancelled.is_set()
    assert task.done()
    assert cleanup_finished.is_set()
    assert research_supervisor._task is None
    assert research_supervisor._stop is None
