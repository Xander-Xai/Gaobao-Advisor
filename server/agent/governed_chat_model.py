"""Governed LangChain chat model for the Deep Agents research worker.

Deep Agents calls the LangChain model internally (planner, subagent turns), so a
plain ``ChatOpenAI`` would bypass the shared RPM/TPM/concurrency governor that
wraps the direct OpenAI call sites. This subclass admits every ``_generate`` /
``_stream`` attempt through :mod:`server.services.llm_call_guard` while keeping
the SDK retry budget at zero (the framework owns its own bounded loop).
"""

from __future__ import annotations

import logging
from typing import Any

from langchain_core.messages import BaseMessage
from langchain_openai import ChatOpenAI

from server.agent.llm_reliability import retry_api_call, retry_call
from server.llm_usage import provider_label
from server.services.llm_call_guard import amodel_call, model_call

logger = logging.getLogger(__name__)


def _estimate_input_tokens(messages: Any) -> int:
    total = 0
    try:
        for message in messages:
            content = getattr(message, "content", message)
            total += len(str(content))
    except Exception:
        return 512
    return max(16, total // 2)


def _usage_from_result(result: Any) -> Any:
    llm_output = getattr(result, "llm_output", None) or {}
    return llm_output.get("token_usage") or llm_output.get("usage")


class GovernedChatOpenAI(ChatOpenAI):
    """``ChatOpenAI`` whose real provider attempts are governor-admitted."""

    def _provider(self) -> str:
        base = getattr(self, "openai_api_base", None) or getattr(self, "base_url", "") or ""
        return provider_label(str(base))

    def _model(self) -> str:
        return getattr(self, "model_name", None) or getattr(self, "model", "unknown")

    def _generate_once(self, messages: list[BaseMessage], stop: Any, run_manager: Any, kwargs: dict[str, Any]):
        with model_call(
            self._provider(),
            self._model(),
            operation="research",
            estimated_input_tokens=_estimate_input_tokens(messages),
        ) as call:
            result = super()._generate(messages, stop=stop, run_manager=run_manager, **kwargs)
            call.settle(_usage_from_result(result))
            return result

    async def _agenerate_once(self, messages: list[BaseMessage], stop: Any, run_manager: Any, kwargs: dict[str, Any]):
        async with amodel_call(
            self._provider(),
            self._model(),
            operation="research",
            estimated_input_tokens=_estimate_input_tokens(messages),
        ) as call:
            result = await super()._agenerate(messages, stop=stop, run_manager=run_manager, **kwargs)
            call.settle(_usage_from_result(result))
            return result

    def _generate(self, messages: list[BaseMessage], stop: Any = None, run_manager: Any = None, **kwargs: Any):
        # Each retry re-enters model_call, so a transient 429/5xx or connection
        # error is admitted again instead of bypassing the shared governor.
        return retry_call(
            lambda: self._generate_once(messages, stop, run_manager, kwargs),
            logger_name=__name__,
            model=self._model(),
            provider=self._provider(),
        )

    async def _agenerate(self, messages: list[BaseMessage], stop: Any = None, run_manager: Any = None, **kwargs: Any):
        return await retry_api_call(
            lambda: self._agenerate_once(messages, stop, run_manager, kwargs),
            logger_name=__name__,
            model=self._model(),
            provider=self._provider(),
        )

    def _stream(self, messages: list[BaseMessage], stop: Any = None, run_manager: Any = None, **kwargs: Any):
        with model_call(
            self._provider(),
            self._model(),
            operation="research",
            estimated_input_tokens=_estimate_input_tokens(messages),
        ) as call:
            try:
                for chunk in super()._stream(messages, stop=stop, run_manager=run_manager, **kwargs):
                    usage = getattr(chunk, "usage_metadata", None) or getattr(chunk, "usage", None)
                    if usage is not None:
                        call.settle(usage)
                    yield chunk
            finally:
                call.settle(None)

    async def _astream(self, messages: list[BaseMessage], stop: Any = None, run_manager: Any = None, **kwargs: Any):
        async with amodel_call(
            self._provider(),
            self._model(),
            operation="research",
            estimated_input_tokens=_estimate_input_tokens(messages),
        ) as call:
            try:
                async for chunk in super()._astream(messages, stop=stop, run_manager=run_manager, **kwargs):
                    usage = getattr(chunk, "usage_metadata", None) or getattr(chunk, "usage", None)
                    if usage is not None:
                        call.settle(usage)
                    yield chunk
            finally:
                call.settle(None)
