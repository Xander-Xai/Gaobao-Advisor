"""Tests for the stdlib JSON logging contract consumed by Promtail."""

from __future__ import annotations

import io
import json
import logging
from datetime import datetime

import pytest

UVICORN_LOGGERS = ("uvicorn", "uvicorn.error", "uvicorn.access", "uvicorn.asgi")


@pytest.fixture(autouse=True)
def _restore_logging_state():
    root = logging.getLogger()
    old_root_handlers = list(root.handlers)
    old_root_level = root.level
    old_uvicorn = {
        name: (
            list(logging.getLogger(name).handlers),
            logging.getLogger(name).propagate,
            logging.getLogger(name).level,
        )
        for name in UVICORN_LOGGERS
    }
    yield
    for handler in list(root.handlers):
        if handler not in old_root_handlers:
            root.removeHandler(handler)
            handler.close()
    root.handlers = old_root_handlers
    root.setLevel(old_root_level)
    for name, (handlers, propagate, level) in old_uvicorn.items():
        logger = logging.getLogger(name)
        logger.handlers = handlers
        logger.propagate = propagate
        logger.setLevel(level)


def _last_json_line(buffer: io.StringIO) -> dict:
    lines = [line for line in buffer.getvalue().splitlines() if line.strip()]
    assert lines, "expected at least one log line"
    return json.loads(lines[-1])


def test_json_logging_emits_promtail_contract():
    from server.logging_config import configure_logging

    buffer = io.StringIO()
    configure_logging(env={"LOG_FORMAT": "json", "LOG_LEVEL": "INFO"}, stream=buffer)
    logging.getLogger("test.logging.contract").info("hello %s", "world")

    payload = _last_json_line(buffer)

    assert set(payload) == {"time", "level", "msg", "logger"}
    assert payload["level"] == "info"
    assert payload["msg"] == "hello world"
    assert payload["logger"] == "test.logging.contract"
    parsed = datetime.fromisoformat(payload["time"].replace("Z", "+00:00"))
    assert parsed.tzinfo is not None


def test_json_logging_drops_extra_fields_and_secrets():
    from server.logging_config import configure_logging

    buffer = io.StringIO()
    configure_logging(
        env={
            "LOG_FORMAT": "json",
            "OPENAI_API_KEY": "sk-test-secret",
            "SESSION_SECRET": "session-secret-value",
        },
        stream=buffer,
    )
    logging.getLogger("test.logging.safety").info(
        "request completed",
        extra={"prompt": "raw user prompt", "token": "tok_should_not_appear"},
    )

    raw = buffer.getvalue()
    payload = _last_json_line(buffer)

    assert set(payload) == {"time", "level", "msg", "logger"}
    assert "raw user prompt" not in raw
    assert "tok_should_not_appear" not in raw
    assert "sk-test-secret" not in raw
    assert "session-secret-value" not in raw
    assert not {
        "prompt",
        "token",
        "secret",
        "password",
        "api_key",
        "messages",
        "input_text",
    } & set(payload)


def test_log_file_enables_json_contract(tmp_path):
    from server.logging_config import configure_logging

    log_path = tmp_path / "gaokao.log"
    buffer = io.StringIO()
    configure_logging(env={"LOG_FILE": str(log_path)}, stream=buffer)
    logging.getLogger("test.logging.file").warning("written to file")

    lines = [line for line in log_path.read_text(encoding="utf-8").splitlines() if line]
    assert len(lines) == 1
    payload = json.loads(lines[0])
    assert set(payload) == {"time", "level", "msg", "logger"}
    assert payload["level"] == "warning"
    assert payload["msg"] == "written to file"
    assert payload["logger"] == "test.logging.file"
    assert _last_json_line(buffer)["msg"] == "written to file"


def test_production_default_uses_json():
    from server.logging_config import configure_logging

    buffer = io.StringIO()
    configure_logging(env={"APP_ENV": "production"}, stream=buffer)
    logging.getLogger("test.logging.prod").info("production line")

    payload = _last_json_line(buffer)
    assert set(payload) == {"time", "level", "msg", "logger"}


def test_non_production_default_stays_text():
    from server.logging_config import configure_logging

    buffer = io.StringIO()
    configure_logging(env={}, stream=buffer)
    logging.getLogger("test.logging.dev").info("plain line")

    line = buffer.getvalue().strip()
    assert not line.startswith("{")
    assert "plain line" in line
