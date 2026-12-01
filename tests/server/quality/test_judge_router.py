"""Regression tests for the LLM judge's no-key path.

The offline demo promises that no API key is required. A placeholder key must
never be used to issue an outbound request carrying the user's text: when no
``LLM_API_KEY`` is configured the judge must skip evaluation entirely.
"""

from __future__ import annotations

import importlib

import pytest

from quality.judge import judge_router
from quality.judge.scorecard import DIMENSION_WEIGHTS


class TestJudgeNoKeyFailClosed:
    @pytest.mark.asyncio
    async def test_evaluate_all_skips_without_key(self, monkeypatch) -> None:
        monkeypatch.delenv("LLM_API_KEY", raising=False)
        monkeypatch.delenv("LLM_PROVIDER", raising=False)

        def _must_not_construct(*args, **kwargs):
            raise AssertionError("judge must not construct an LLM client without an API key")

        monkeypatch.setattr(judge_router, "AsyncOpenAI", _must_not_construct)

        router = judge_router.JudgeRouter()
        scores = await router.evaluate_all("query", "reply")

        assert len(scores) == len(DIMENSION_WEIGHTS)
        assert all(s.unscored for s in scores)
        assert all("LLM_API_KEY" in s.reason for s in scores)

    @pytest.mark.asyncio
    async def test_evaluate_dimension_skips_without_key(self, monkeypatch) -> None:
        monkeypatch.delenv("LLM_API_KEY", raising=False)
        monkeypatch.delenv("LLM_PROVIDER", raising=False)

        def _must_not_construct(*args, **kwargs):
            raise AssertionError("judge must not construct an LLM client without an API key")

        monkeypatch.setattr(judge_router, "AsyncOpenAI", _must_not_construct)

        score = await judge_router.JudgeRouter().evaluate_dimension("factual", "query", "reply")

        assert score.unscored is True
        assert score.reason


class TestJudgeTimeoutBudget:
    """The per-dimension budget is operator-configurable with a safe default.

    A slow provider model can exhaust the default budget, and an "unscored"
    grade discards the model answer. The environment override must work, and an
    invalid value must fall back to the documented default instead of disabling
    grading.
    """

    @staticmethod
    def _reload(monkeypatch, value):
        import importlib

        if value is None:
            monkeypatch.delenv("GAOBAO_JUDGE_TIMEOUT_SECONDS", raising=False)
        else:
            monkeypatch.setenv("GAOBAO_JUDGE_TIMEOUT_SECONDS", value)
        return importlib.reload(judge_router)

    def test_default_budget_is_unchanged(self, monkeypatch) -> None:
        try:
            assert self._reload(monkeypatch, None).EVALUATE_TIMEOUT_SECONDS == 15
        finally:
            importlib.reload(judge_router)

    def test_operator_can_raise_the_budget(self, monkeypatch) -> None:
        try:
            assert self._reload(monkeypatch, "90").EVALUATE_TIMEOUT_SECONDS == 90
        finally:
            importlib.reload(judge_router)

    @pytest.mark.parametrize("value", ["not-a-number", "0", "4", "301", "-10"])
    def test_invalid_budget_falls_back_to_the_default(self, monkeypatch, value: str) -> None:
        try:
            assert self._reload(monkeypatch, value).EVALUATE_TIMEOUT_SECONDS == 15
        finally:
            importlib.reload(judge_router)


class TestJudgeThinkingCompatibility:
    """Hybrid-reasoning models must not spend the judge budget on hidden thought."""

    def test_qwen3_disables_thinking_by_default(self, monkeypatch) -> None:
        monkeypatch.delenv("GAOBAO_JUDGE_DISABLE_THINKING", raising=False)
        assert judge_router._judge_extra_body("Qwen/Qwen3-8B") == {"enable_thinking": False}

    def test_non_reasoning_model_is_untouched_by_default(self, monkeypatch) -> None:
        monkeypatch.delenv("GAOBAO_JUDGE_DISABLE_THINKING", raising=False)
        assert judge_router._judge_extra_body("gpt-4o") == {}

    def test_operator_can_disable_the_override(self, monkeypatch) -> None:
        monkeypatch.setenv("GAOBAO_JUDGE_DISABLE_THINKING", "false")
        assert judge_router._judge_extra_body("Qwen/Qwen3-8B") == {}

    def test_operator_can_force_the_override(self, monkeypatch) -> None:
        monkeypatch.setenv("GAOBAO_JUDGE_DISABLE_THINKING", "true")
        assert judge_router._judge_extra_body("some-other-model") == {"enable_thinking": False}
