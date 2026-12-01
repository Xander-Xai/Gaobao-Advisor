"""The diagnostic judge must not dominate user-visible latency."""

from __future__ import annotations

import asyncio
import time

import pytest

import quality.judge as judge_module
from quality.judge import QualityJudge


@pytest.mark.asyncio
async def test_total_budget_marks_dimensions_unscored(monkeypatch: pytest.MonkeyPatch) -> None:
    async def _slow_evaluate_all(**kwargs):
        await asyncio.sleep(5)
        raise AssertionError("evaluate_all should have been cancelled by the total budget")

    judge = QualityJudge(model_name="fake")
    monkeypatch.setattr(judge._router, "evaluate_all", _slow_evaluate_all)
    monkeypatch.setattr(judge_module, "_judge_total_timeout_seconds", lambda: 0.05)

    started = time.monotonic()
    result = await judge.evaluate("问题", "回答 680分", context={"knowledge_chunks": "知识库不含该数字"})
    elapsed = time.monotonic() - started

    assert elapsed < 1.0
    assert result.dimensions
    assert all(d.unscored for d in result.dimensions)
    # Deterministic hallucination detection is still applied on timeout.
    assert any(flag.startswith("numeric:") for flag in result.hallucination_flags)


@pytest.mark.asyncio
async def test_budget_does_not_change_successful_scores(monkeypatch: pytest.MonkeyPatch) -> None:
    from quality.judge.scorecard import DIMENSION_WEIGHTS, DimensionScore

    async def _fast_evaluate_all(**kwargs):
        return [DimensionScore(dimension=dim, score=90.0) for dim in DIMENSION_WEIGHTS]

    judge = QualityJudge(model_name="fake")
    monkeypatch.setattr(judge._router, "evaluate_all", _fast_evaluate_all)
    monkeypatch.setattr(judge_module, "_judge_total_timeout_seconds", lambda: 5.0)

    result = await judge.evaluate("问题", "一个没有数字的回答", context={})
    assert not any(d.unscored for d in result.dimensions)
    assert result.aggregate_score == 90.0
