"""Stdlib-only structured logging configuration aligned with Promtail's JSON schema.

Contract (see ``monitoring/promtail-config.yml``):
When ``LOG_FORMAT=json``, ``LOG_FILE`` is set, or ``APP_ENV=production`` (unless
``LOG_FORMAT=text`` is explicitly requested), emit one JSON object per line with
exactly four keys: ``time`` (RFC3339 UTC), ``level`` (lowercase), ``msg``, and
``logger``. Arbitrary ``extra`` attributes and secret-like fields are dropped so
raw prompts, tokens, or credentials cannot leak through structured formatting.
"""

from __future__ import annotations

import json
import logging
import os
import sys
from collections.abc import Mapping
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, TextIO

UVICORN_LOGGERS = ("uvicorn", "uvicorn.error", "uvicorn.access", "uvicorn.asgi")
_TRUTHY_JSON_ENVS = {"production", "prod"}


class PromtailJsonFormatter(logging.Formatter):
    """Emit strictly bounded JSON records matching Promtail's pipeline stages."""

    def format(self, record: logging.LogRecord) -> str:
        ts = datetime.fromtimestamp(record.created, tz=timezone.utc).isoformat().replace("+00:00", "Z")
        payload = {
            "time": ts,
            "level": record.levelname.lower(),
            "msg": record.getMessage(),
            "logger": record.name,
        }
        return json.dumps(payload, ensure_ascii=False)


def _should_use_json(env: Mapping[str, str], log_file: str) -> bool:
    fmt = env.get("LOG_FORMAT", "").strip().lower()
    if fmt == "json":
        return True
    if fmt == "text":
        return False
    if log_file:
        return True
    return env.get("APP_ENV", "").strip().lower() in _TRUTHY_JSON_ENVS


def configure_logging(
    *,
    env: Mapping[str, str] | None = None,
    stream: TextIO | None = None,
    default_level: str = "INFO",
) -> dict[str, Any]:
    """Configure root and uvicorn loggers using stdlib handlers only."""
    cfg = os.environ if env is None else env
    level_name = cfg.get("LOG_LEVEL", default_level).strip().upper() or default_level
    level = getattr(logging, level_name, logging.INFO)
    log_file = cfg.get("LOG_FILE", "").strip()
    use_json = _should_use_json(cfg, log_file)

    formatter: logging.Formatter = (
        PromtailJsonFormatter()
        if use_json
        else logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s")
    )

    handlers: list[logging.Handler] = []
    stream_handler = logging.StreamHandler(stream if stream is not None else sys.stderr)
    stream_handler.setFormatter(formatter)
    handlers.append(stream_handler)

    if log_file:
        path = Path(log_file)
        path.parent.mkdir(parents=True, exist_ok=True)
        file_handler = logging.FileHandler(path, encoding="utf-8")
        file_handler.setFormatter(formatter)
        handlers.append(file_handler)

    root = logging.getLogger()
    old_handlers = list(root.handlers)
    root.handlers = handlers
    root.setLevel(level)
    for old in old_handlers:
        if old not in handlers and isinstance(old, logging.FileHandler):
            try:
                old.close()
            except Exception:
                pass

    for name in UVICORN_LOGGERS:
        uv_logger = logging.getLogger(name)
        uv_logger.handlers = []
        uv_logger.propagate = True
        uv_logger.setLevel(level)

    return {"format": "json" if use_json else "text", "level": level_name, "log_file": log_file or None}
