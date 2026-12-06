"""Tests for the unified research model-call counting boundary.

These exercise the pure attribution helpers with a synthetic journal and request
log, including the historical failure mode: a reused log that accumulated calls
from several runs (90 + 82 + 77 = 249) while only 77 belong to the final run.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from benchmarks.research_eval_synthetic_12 import (
    _attribute_model_calls,
    _journal_windows,
    _overlapping_run_pairs,
    _read_log_events,
    _unified_call_summary,
)


def _make_journal(path: Path, runs: dict[str, tuple[float, float]]) -> None:
    conn = sqlite3.connect(path)
    try:
        conn.execute("CREATE TABLE authorized_research_runs (id TEXT PRIMARY KEY, created REAL, updated REAL)")
        conn.executemany(
            "INSERT INTO authorized_research_runs (id, created, updated) VALUES (?, ?, ?)",
            [(rid, created, updated) for rid, (created, updated) in runs.items()],
        )
        conn.commit()
    finally:
        conn.close()


def test_fresh_run_log_is_fully_attributed(tmp_path: Path) -> None:
    journal = tmp_path / "research.sqlite"
    _make_journal(journal, {"research_a": (100.0, 110.0), "research_b": (200.0, 215.0)})
    log = tmp_path / "llm-requests.jsonl"
    rows = []
    for t in (101, 102, 103):
        rows.append({"event": "end", "at": float(t)})
    for t in (201, 205, 210):
        rows.append({"event": "error", "at": float(t)})
    log.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")

    tasks = [{"run_id": "research_a"}, {"run_id": "research_b"}]
    summary = _unified_call_summary(tasks, _read_log_events(log), str(journal))

    assert summary["model_calls"] == 6
    assert summary["model_calls_attributed"] == 6
    assert summary["model_calls_unattributed"] == 0
    assert tasks[0]["model_calls"] == 3
    assert tasks[1]["model_calls"] == 3


def test_shared_cumulative_log_gap_is_surfaced(tmp_path: Path) -> None:
    # Reproduces the historical 249-vs-77 situation: the retained log holds
    # earlier runs' calls that are outside this run's journal window.
    journal = tmp_path / "research.sqlite"
    _make_journal(journal, {"research_final": (1000.0, 1020.0)})
    log = tmp_path / "llm-requests.jsonl"
    earlier = [{"event": "end", "at": float(t)} for t in range(0, 172)]
    current = [{"event": "end", "at": float(t)} for t in range(1001, 1021)]
    log.write_text("\n".join(json.dumps(r) for r in earlier + current) + "\n", encoding="utf-8")

    tasks = [{"run_id": "research_final"}]
    summary = _unified_call_summary(tasks, _read_log_events(log), str(journal))

    assert summary["model_calls"] == 192  # whole retained log
    assert summary["model_calls_attributed"] == 20
    assert summary["model_calls_unattributed"] == 172
    assert tasks[0]["model_calls"] == 20


def test_missing_journal_attributes_nothing(tmp_path: Path) -> None:
    log = tmp_path / "llm-requests.jsonl"
    log.write_text(json.dumps({"event": "end", "at": 1.0}) + "\n", encoding="utf-8")
    tasks = [{"run_id": "research_missing"}]
    assert _attribute_model_calls(tasks, _read_log_events(log), _journal_windows("")) == 0
    assert "model_calls" in tasks[0] and tasks[0]["model_calls"] == 0


def test_overlapping_windows_do_not_double_count(tmp_path: Path) -> None:
    # A timed-out client can leave run A's journal window open while run B
    # starts. The overlap event must be assigned once (to the active run), not
    # counted for both tasks, and the overlap must be surfaced.
    journal = tmp_path / "research.sqlite"
    _make_journal(journal, {"research_a": (100.0, 220.0), "research_b": (200.0, 260.0)})
    log = tmp_path / "llm-requests.jsonl"
    rows = [
        {"event": "end", "at": 110.0},  # only A
        {"event": "end", "at": 210.0},  # overlap A/B -> active B
        {"event": "end", "at": 250.0},  # only B
    ]
    log.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")

    tasks = [{"run_id": "research_a"}, {"run_id": "research_b"}]
    summary = _unified_call_summary(tasks, _read_log_events(log), str(journal))

    assert summary["model_calls"] == 3
    assert summary["model_calls_attributed"] == 3
    assert summary["model_calls_unattributed"] == 0
    assert summary["model_calls_ambiguous_events"] == 1
    assert summary["model_calls_window_overlaps"] == [["research_a", "research_b"]]
    assert tasks[0]["model_calls"] + tasks[1]["model_calls"] == 3
    assert _overlapping_run_pairs(_journal_windows(str(journal))) == [["research_a", "research_b"]]
