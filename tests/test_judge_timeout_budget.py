"""Regression: the judge budget is operator-configurable with a safe default.

A slow provider model can exhaust the default per-dimension budget, and an
"unscored" grade discards the model answer. The environment override must
therefore work, and an invalid value must fall back to the documented default
instead of disabling grading.
"""

from __future__ import annotations

import importlib

import pytest


@pytest.fixture()
def judge_router(monkeypatch):
    import quality.judge.judge_router as router

    def reload_with(value: str | None):
        if value is None:
            monkeypatch.delenv("GAOBAO_JUDGE_TIMEOUT_SECONDS", raising=False)
        else:
            monkeypatch.setenv("GAOBAO_JUDGE_TIMEOUT_SECONDS", value)
        return importlib.reload(router)

    yield reload_with
    monkeypatch.delenv("GAOBAO_JUDGE_TIMEOUT_SECONDS", raising=False)
    importlib.reload(router)


def test_default_budget_is_unchanged(judge_router):
    router = judge_router(None)
    assert router.EVALUATE_TIMEOUT_SECONDS == 15


def test_operator_can_raise_the_budget(judge_router):
    router = judge_router("90")
    assert router.EVALUATE_TIMEOUT_SECONDS == 90


@pytest.mark.parametrize("value", ["not-a-number", "0", "4", "301", "-10"])
def test_invalid_budget_falls_back_to_the_default(judge_router, value):
    router = judge_router(value)
    assert router.EVALUATE_TIMEOUT_SECONDS == 15
