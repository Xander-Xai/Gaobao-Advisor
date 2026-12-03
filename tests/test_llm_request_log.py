"""Metadata-only model-call trace must never persist prompts or credentials."""

from __future__ import annotations

import json

from langchain_core.outputs import LLMResult

from server.llm_request_log import JsonlUsageHandler, model_callbacks


def test_jsonl_handler_records_usage_and_reported_model(tmp_path):
    path = tmp_path / "calls.jsonl"
    handler = JsonlUsageHandler(str(path), provider="example.invalid", requested_model="MiniMax-M3.1-Flash")
    handler.on_llm_end(
        LLMResult(
            generations=[],
            llm_output={
                "model_name": "MiniMax-M3.1-Flash",
                "token_usage": {"prompt_tokens": 12, "completion_tokens": 3, "cached_tokens": 4},
            },
        )
    )
    row = json.loads(path.read_text().strip())
    assert row["event"] == "end"
    assert row["requested_model"] == "MiniMax-M3.1-Flash"
    assert row["reported_model"] == "MiniMax-M3.1-Flash"
    assert row["usage"] == {"input_tokens": 12, "output_tokens": 3, "cached_tokens": 4}
    assert "prompt" not in row and "response" not in row and "authorization" not in row


def test_model_callbacks_is_disabled_without_explicit_path(monkeypatch):
    monkeypatch.delenv("GAOBAO_LLM_REQUEST_LOG", raising=False)
    assert model_callbacks() == []
