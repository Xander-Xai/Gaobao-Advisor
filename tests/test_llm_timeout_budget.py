"""The draft-generation timeout budget is operator-configurable and stable by default.

A slow provider model can exceed the default budget, and a discarded draft is
replaced by the deterministic fallback template without a review reason code.
The environment override must therefore work, and an invalid value must fall
back to the documented default instead of removing the timeout protection.
"""

from __future__ import annotations

import pytest

from config.loader import (
    DEFAULT_LLM_TIMEOUT_SECONDS,
    DEFAULT_PROVIDER_TIMEOUT_SECONDS,
    MAX_LLM_TIMEOUT_SECONDS,
    MIN_LLM_TIMEOUT_SECONDS,
    llm_timeout_seconds,
    load_llm_config,
    provider_timeout_seconds,
)


class TestLlmTimeoutBudget:
    def test_default_budget_is_unchanged(self, monkeypatch) -> None:
        monkeypatch.delenv("GAOBAO_LLM_TIMEOUT_SECONDS", raising=False)
        assert llm_timeout_seconds() == DEFAULT_LLM_TIMEOUT_SECONDS == 120.0

    def test_operator_can_raise_the_budget(self, monkeypatch) -> None:
        monkeypatch.setenv("GAOBAO_LLM_TIMEOUT_SECONDS", "300")
        assert llm_timeout_seconds() == 300.0

    def test_operator_can_lower_the_budget(self, monkeypatch) -> None:
        monkeypatch.setenv("GAOBAO_LLM_TIMEOUT_SECONDS", "30")
        assert llm_timeout_seconds() == 30.0

    @pytest.mark.parametrize("value", ["not-a-number", "", "0", "4", "601", "-10"])
    def test_invalid_budget_falls_back_to_the_default(self, monkeypatch, value: str) -> None:
        monkeypatch.setenv("GAOBAO_LLM_TIMEOUT_SECONDS", value)
        assert llm_timeout_seconds() == DEFAULT_LLM_TIMEOUT_SECONDS

    def test_documented_range_is_enforced(self) -> None:
        assert MIN_LLM_TIMEOUT_SECONDS == 5.0
        assert MAX_LLM_TIMEOUT_SECONDS == 600.0

    def test_config_exposes_the_budget(self, monkeypatch) -> None:
        monkeypatch.setenv("GAOBAO_LLM_TIMEOUT_SECONDS", "240")
        assert load_llm_config()["timeout"] == 240.0

    def test_config_keeps_the_default_without_the_override(self, monkeypatch) -> None:
        monkeypatch.delenv("GAOBAO_LLM_TIMEOUT_SECONDS", raising=False)
        assert load_llm_config()["timeout"] == DEFAULT_LLM_TIMEOUT_SECONDS


class TestHarnessProviderTimeoutBudget:
    """The research Harness must read the same operator knob as the benchmark."""

    def test_default_budget_is_unchanged(self, monkeypatch) -> None:
        monkeypatch.delenv("GAOBAO_PROVIDER_TIMEOUT_SECONDS", raising=False)
        assert provider_timeout_seconds() == DEFAULT_PROVIDER_TIMEOUT_SECONDS == 20.0

    def test_operator_can_raise_the_budget(self, monkeypatch) -> None:
        monkeypatch.setenv("GAOBAO_PROVIDER_TIMEOUT_SECONDS", "120")
        assert provider_timeout_seconds() == 120.0

    @pytest.mark.parametrize("value", ["not-a-number", "", "0", "4", "601", "-10"])
    def test_invalid_budget_falls_back_to_the_default(self, monkeypatch, value: str) -> None:
        monkeypatch.setenv("GAOBAO_PROVIDER_TIMEOUT_SECONDS", value)
        assert provider_timeout_seconds() == DEFAULT_PROVIDER_TIMEOUT_SECONDS


class TestChatDraftUsesTheConfiguredBudget:
    """The chat draft client must use the configured budget, not a literal."""

    async def test_draft_client_uses_the_configured_timeout(self, monkeypatch) -> None:
        import server.graph.nodes.llm_node as llm_node

        monkeypatch.setenv("LLM_API_KEY", "test-key")
        monkeypatch.setenv("GAOBAO_LLM_TIMEOUT_SECONDS", "240")
        monkeypatch.setattr(llm_node, "_config", None)
        captured: dict[str, object] = {}

        class _Recorder:
            def __init__(self, **kwargs: object) -> None:
                captured.update(kwargs)

            async def __aenter__(self) -> _Recorder:
                return self

            async def __aexit__(self, *exc_info: object) -> bool:
                return False

        monkeypatch.setattr(llm_node, "AsyncOpenAI", _Recorder)
        monkeypatch.setattr(llm_node, "_build_chat_context_async", _stub_context)

        reply, degraded = await llm_node.generate_chat_candidate({"template_reply": "fallback"})

        assert captured.get("timeout") == 240.0
        assert degraded is True
        assert reply == "fallback"


async def _stub_context(state, system_prompt):  # noqa: ANN001 - test double
    class _Context:
        messages = []
        status = "ok"
        omitted_messages = 0
        estimated_tokens = 0

    return _Context()
