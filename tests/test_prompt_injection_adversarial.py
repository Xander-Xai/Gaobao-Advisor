"""Adversarial and benign regression corpus for the chat input detector."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from server.middleware.security import detect_injection

CASES = json.loads((Path(__file__).parent / "fixtures" / "prompt_injection_cases.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("case", CASES, ids=[case["id"] for case in CASES])
def test_frozen_prompt_injection_cases(case):
    assert detect_injection(case["text"]) is case["malicious"]
