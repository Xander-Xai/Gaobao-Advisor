"""Lock the deterministic evidence-gate calibration probes.

Ensures correct answers are not false-killed and forged numbers/entities are not
false-accepted by the containment / 4-gram / hard-flag gates.
"""

from __future__ import annotations

from benchmarks.evidence_gate_probes import _run


def test_gate_probes_have_no_false_kill_or_accept() -> None:
    result = _run()
    summary = result["summary"]
    assert summary["false_kill"] == 0, summary["false_kill_probes"]
    assert summary["false_accept"] == 0, summary["false_accept_probes"]
    # The corpus must retain both positive and negative coverage.
    assert summary["expected_accept"] >= 5
    assert summary["expected_reject"] >= 5
