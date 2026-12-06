"""SQLite-only tests for the read-only admissions duplicate audit tool.

No MySQL, Docker or Alembic is required. The temporary database has no unique
constraints so both exact and conflicting duplicate groups can be created.
"""

from __future__ import annotations

import json

import pytest
from sqlalchemy import create_engine, text

from scripts.admissions_duplicate_audit import build_report, main

SCHEMA = """
CREATE TABLE admission_scores (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    school_id INTEGER NOT NULL,
    major_id INTEGER,
    province VARCHAR(20) NOT NULL,
    year INTEGER NOT NULL,
    batch VARCHAR(20) NOT NULL,
    standardized_batch VARCHAR(20),
    subject_type VARCHAR(10) NOT NULL,
    min_score INTEGER,
    avg_score FLOAT,
    max_score INTEGER,
    min_rank INTEGER,
    plan_count INTEGER
)
"""

INSERT = """
INSERT INTO admission_scores
    (school_id, major_id, province, year, batch, standardized_batch, subject_type,
     min_score, avg_score, max_score, min_rank, plan_count)
VALUES
    (:school_id, :major_id, :province, :year, :batch, :standardized_batch, :subject_type,
     :min_score, :avg_score, :max_score, :min_rank, :plan_count)
"""


def _seed(db_path) -> str:
    url = f"sqlite:///{db_path}"
    engine = create_engine(url)
    with engine.begin() as connection:
        connection.execute(text(SCHEMA))
        base = {
            "province": "示例省",
            "year": 2025,
            "batch": "本科批",
            "standardized_batch": "本科批",
            "subject_type": "物理类",
            "min_score": 600,
            "avg_score": 610.0,
            "max_score": 620,
            "min_rank": 2000,
            "plan_count": 5,
        }
        # Exact school-level duplicate (major_id IS NULL -> major_key 0).
        connection.execute(text(INSERT), {**base, "school_id": 1, "major_id": None})
        connection.execute(text(INSERT), {**base, "school_id": 1, "major_id": None})
        # Conflicting duplicate on a real major.
        connection.execute(text(INSERT), {**base, "school_id": 2, "major_id": 10})
        connection.execute(
            text(INSERT),
            {**base, "school_id": 2, "major_id": 10, "min_score": 555, "min_rank": 9999},
        )
        # Clean single row: must not be reported.
        connection.execute(text(INSERT), {**base, "school_id": 3, "major_id": None})
    engine.dispose()
    return url


def test_audit_classifies_identical_and_conflicting_groups(tmp_path):
    url = _seed(tmp_path / "audit.db")
    engine = create_engine(url)
    try:
        report = build_report(engine)
    finally:
        engine.dispose()

    summary = report["summary"]
    assert summary["duplicate_groups"] == 2
    assert summary["duplicate_rows"] == 4
    assert summary["identical_groups"] == 1
    assert summary["conflicting_groups"] == 1
    assert summary["has_duplicates"] is True
    assert report["read_only"] is True
    assert report["database_writes"] is False

    by_key = {tuple(group["business_key"].values()): group for group in report["groups"]}
    identical = next(group for group in by_key.values() if group["business_key"]["school_id"] == 1)
    conflicting = next(group for group in by_key.values() if group["business_key"]["school_id"] == 2)
    assert identical["classification"] == "identical"
    assert identical["conflicting_fields"] == []
    assert len(identical["candidate_redundant_ids"]) == 1
    assert conflicting["classification"] == "conflicting"
    assert set(conflicting["conflicting_fields"]) == {"min_score", "min_rank"}
    assert conflicting["candidate_redundant_ids"] == []
    assert conflicting["suggested_merge"]["type"] == "manual_field_merge"


def test_limit_reports_unexamined_groups(tmp_path):
    url = _seed(tmp_path / "audit-limit.db")
    engine = create_engine(url)
    try:
        report = build_report(engine, limit=1)
    finally:
        engine.dispose()

    assert report["summary"]["duplicate_groups"] == 2
    assert report["summary"]["duplicate_rows"] == 4
    assert report["summary"]["examined_groups"] == 1
    assert report["summary"]["unexamined_groups"] == 1


def test_cli_plan_is_written_and_database_is_untouched(tmp_path, capsys):
    db_path = tmp_path / "audit-cli.db"
    url = _seed(db_path)
    plan_path = tmp_path / "plan.json"

    assert main(["--db-url", url, "--json", "--plan", str(plan_path)]) == 0

    stdout = capsys.readouterr().out
    report = json.loads(stdout)
    assert report["summary"]["duplicate_groups"] == 2
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    assert plan["mode"] == "review_only_no_database_writes"
    assert len(plan["groups"]) == 2
    assert all(group["proposed_action"] for group in plan["groups"])

    engine = create_engine(url)
    try:
        with engine.connect() as connection:
            assert connection.execute(text("SELECT COUNT(*) FROM admission_scores")).scalar_one() == 5
    finally:
        engine.dispose()


@pytest.mark.parametrize("argv", [["--db-url", ""]])
def test_missing_db_url_is_rejected(argv):
    with pytest.raises(SystemExit) as excinfo:
        main(argv)
    assert excinfo.value.code == 2
