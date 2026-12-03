"""Optional metadata-only JSONL trace for real model calls.

The file never receives prompts, completions, headers, credentials or tool
payloads. It is intentionally separate from the product response path and is
disabled unless an operator sets an absolute private path.
"""

from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path
from typing import Any

from langchain_core.callbacks import BaseCallbackHandler

_LOCK = threading.Lock()


def _count(value: Any) -> int | None:
    return value if type(value) is int and value >= 0 else None


def _first_count(*values: Any) -> int | None:
    for value in values:
        parsed = _count(value)
        if parsed is not None:
            return parsed
    return None


def _usage(llm_output: dict[str, Any]) -> dict[str, int | None]:
    usage = llm_output.get("token_usage") or llm_output.get("usage") or {}
    if not isinstance(usage, dict):
        usage = {}
    details = usage.get("prompt_tokens_details")
    details = details if isinstance(details, dict) else {}
    return {
        "input_tokens": _first_count(usage.get("input_tokens"), usage.get("prompt_tokens")),
        "output_tokens": _first_count(usage.get("output_tokens"), usage.get("completion_tokens")),
        "cached_tokens": _first_count(usage.get("cached_tokens"), details.get("cached_tokens")),
    }


def _append(path: str, record: dict[str, Any]) -> None:
    target = Path(path)
    if not target.is_absolute() or target.is_symlink() or target.parent.is_symlink():
        raise ValueError("LLM request log must be an absolute, non-symlink path")
    target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    line = json.dumps(record, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n"
    fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_APPEND | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "a", encoding="utf-8") as handle:
        handle.write(line)


class JsonlUsageHandler(BaseCallbackHandler):
    """Record one redacted metadata row per completed or failed model call."""

    def __init__(self, path: str, *, provider: str | None = None, requested_model: str | None = None):
        self.path = path
        self.provider = provider
        self.requested_model = requested_model
        self._started = time.monotonic()

    def on_llm_start(self, serialized, prompts, **kwargs):  # noqa: ANN001, ARG002
        self._started = time.monotonic()

    def on_chat_model_start(self, serialized, messages, **kwargs):  # noqa: ANN001, ARG002
        self._started = time.monotonic()

    def on_llm_end(self, response, **kwargs):  # noqa: ANN001, ARG002
        output = getattr(response, "llm_output", None)
        output = output if isinstance(output, dict) else {}
        record = {
            "schema": "gaobao-llm-request/v1",
            "at": time.time(),
            "event": "end",
            "provider": self.provider,
            "requested_model": self.requested_model,
            "reported_model": output.get("model_name") or output.get("model"),
            "usage": _usage(output),
            "latency_ms": int((time.monotonic() - self._started) * 1000),
        }
        with _LOCK:
            _append(self.path, record)

    def on_llm_error(self, error, **kwargs):  # noqa: ANN001, ARG002
        record = {
            "schema": "gaobao-llm-request/v1",
            "at": time.time(),
            "event": "error",
            "provider": self.provider,
            "requested_model": self.requested_model,
            "error_type": type(error).__name__,
            "usage": {"input_tokens": None, "output_tokens": None, "cached_tokens": None},
            "latency_ms": int((time.monotonic() - self._started) * 1000),
        }
        with _LOCK:
            _append(self.path, record)


def model_callbacks(provider: str | None = None, model: str | None = None) -> list[BaseCallbackHandler]:
    path = os.getenv("GAOBAO_LLM_REQUEST_LOG", "").strip()
    if not path:
        return []
    return [JsonlUsageHandler(path, provider=provider, requested_model=model)]
