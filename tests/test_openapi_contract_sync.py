"""Committed OpenAPI contracts must match the current FastAPI routes."""

from __future__ import annotations

import json
from pathlib import Path

import yaml

from server.main import app

ROOT = Path(__file__).resolve().parents[1]


def test_openapi_json_matches_runtime_application_contract():
    committed = json.loads((ROOT / "openapi.json").read_text(encoding="utf-8"))
    assert committed == app.openapi(), "Run `python scripts/export_openapi.py` and commit the generated contract"


def test_openapi_yaml_matches_runtime_application_contract():
    committed = yaml.safe_load((ROOT / "openapi.yaml").read_text(encoding="utf-8"))
    assert committed == app.openapi(), "Run `python scripts/export_openapi.py` and commit the generated contract"
