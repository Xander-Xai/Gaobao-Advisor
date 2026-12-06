"""Real MySQL regression: school-level (NULL major_id) rows must dedupe.

The Java publish path issues a MySQL ``INSERT ... ON DUPLICATE KEY UPDATE``
against ``admission_scores``. Rows with ``major_id IS NULL`` are school-level
scores. Before migration ``20261206_0013`` the unique key included ``major_id``,
but MySQL treats NULLs as distinct, so republishing a school-level row inserted
a duplicate instead of updating it. This test proves the functional unique index
makes the repository upsert collapse to a single published row.

Requires ``MYSQL_TEST_URL``; the database name must contain ``test``. The
fixture only drops/recreates tables inside that guarded disposable schema.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest
from sqlalchemy import create_engine, inspect, text

from tests.mysql_guard import MARKER_TABLE, ensure_test_database

MYSQL_URL = os.getenv("MYSQL_TEST_URL", "").strip()
ROOT = Path(__file__).resolve().parent.parent
pytestmark = [
    pytest.mark.mysql,
    pytest.mark.skipif(not MYSQL_URL, reason="MYSQL_TEST_URL is not set"),
]

INDEX = "uq_admission_score_null_major"

# Verbatim copy of AdmissionImportWriteRepository.upsertAdmissionScore().
UPSERT_SQL = """
INSERT INTO admission_scores
 (school_id, major_id, province, year, batch, standardized_batch, subject_type,
  min_score, avg_score, max_score, min_rank, plan_count)
 VALUES (:schoolId, :majorId, :province, :year, :batch, :standardizedBatch, :subjectType,
  :minScore, :avgScore, :maxScore, :minRank, :planCount) AS new
 ON DUPLICATE KEY UPDATE
  standardized_batch = new.standardized_batch,
  min_score = new.min_score, avg_score = new.avg_score, max_score = new.max_score,
  min_rank = new.min_rank, plan_count = new.plan_count
"""


def _run(*args: str, module: str = "db.migrate") -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "DATABASE_URL": MYSQL_URL, "APP_ENV": "development"}
    return subprocess.run(
        [sys.executable, "-m", module, *args],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
    )


def _drop_all(engine) -> None:
    tables = [name for name in inspect(engine).get_table_names() if name != MARKER_TABLE]
    with engine.begin() as connection:
        connection.execute(text("SET FOREIGN_KEY_CHECKS=0"))
        for name in tables:
            connection.execute(text(f"DROP TABLE IF EXISTS `{name}`"))
        connection.execute(text("SET FOREIGN_KEY_CHECKS=1"))


def _upsert(connection, **overrides):
    params = {
        "schoolId": 1,
        "majorId": None,
        "province": "示例省",
        "year": 2025,
        "batch": "本科一批",
        "standardizedBatch": "本科一批",
        "subjectType": "物理",
        "minScore": 600,
        "avgScore": 610.0,
        "maxScore": 620,
        "minRank": 2000,
        "planCount": 5,
    }
    params.update(overrides)
    connection.execute(text(UPSERT_SQL), params)


def _seed_school(connection) -> None:
    connection.execute(
        text(
            "INSERT INTO schools (id, name, province, city, level, school_type) "
            "VALUES (1, '空专业回归大学', '示例省', '示例市', '本科', '综合')"
        )
    )


def _score_count(connection, *, major_id):
    if major_id is None:
        clause = "major_id IS NULL"
        params = {}
    else:
        clause = "major_id = :major_id"
        params = {"major_id": major_id}
    return connection.execute(
        text(f"SELECT COUNT(*) FROM admission_scores WHERE school_id = 1 AND {clause}"),
        params,
    ).scalar_one()


@pytest.fixture
def migrated_mysql():
    engine = create_engine(MYSQL_URL, pool_pre_ping=True)
    ensure_test_database(engine, MYSQL_URL)
    _drop_all(engine)
    result = _run("upgrade")
    assert result.returncode == 0, result.stderr
    try:
        yield engine
    finally:
        _drop_all(engine)
        engine.dispose()


def test_functional_unique_index_exists(migrated_mysql):
    indexes = {item["name"]: item for item in inspect(migrated_mysql).get_indexes("admission_scores")}
    assert indexes[INDEX]["unique"] is True


def test_school_level_republish_updates_instead_of_duplicating(migrated_mysql):
    with migrated_mysql.begin() as connection:
        _seed_school(connection)
        _upsert(connection, majorId=None, minScore=600)
        _upsert(connection, majorId=None, minScore=650, avgScore=660.0, minRank=1000)

        assert _score_count(connection, major_id=None) == 1, "school-level republish must not insert a duplicate"
        row = connection.execute(
            text("SELECT min_score, avg_score, min_rank FROM admission_scores WHERE school_id = 1 AND major_id IS NULL")
        ).one()
        assert row[0] == 650
        assert row[1] == 660.0
        assert row[2] == 1000


def test_non_null_major_upsert_still_updates(migrated_mysql):
    with migrated_mysql.begin() as connection:
        _seed_school(connection)
        connection.execute(
            text(
                "INSERT INTO majors (id, name, category, sub_category, education_level, is_hot) "
                "VALUES (10, '计算机科学与技术', '工学', '计算机类', '本科', 1)"
            )
        )
        _upsert(connection, majorId=10, minScore=500)
        _upsert(connection, majorId=10, minScore=580)
        # A school-level row for the same school/province/year must still coexist.
        _upsert(connection, majorId=None, minScore=600)

        assert _score_count(connection, major_id=10) == 1
        assert _score_count(connection, major_id=None) == 1
        major_min = connection.execute(
            text("SELECT min_score FROM admission_scores WHERE school_id = 1 AND major_id = 10")
        ).scalar_one()
        assert major_min == 580


def test_upgrade_aborts_on_preexisting_duplicate_school_level_rows(migrated_mysql):
    # Roll back to the pre-fix revision so the functional index is dropped, then
    # seed the exact corruption the guard is meant to catch.
    downgrade = _run("downgrade", "20261206_0012", module="alembic")
    assert downgrade.returncode == 0, downgrade.stderr

    with migrated_mysql.begin() as connection:
        _seed_school(connection)
        for score in (600, 610):
            connection.execute(
                text(
                    "INSERT INTO admission_scores "
                    "(school_id, major_id, province, year, batch, subject_type, min_score) "
                    "VALUES (1, NULL, '示例省', 2025, '本科一批', '物理', :score)"
                ),
                {"score": score},
            )

    upgrade = _run("upgrade")
    assert upgrade.returncode != 0
    assert "duplicate school-level rows" in upgrade.stderr
    with migrated_mysql.connect() as connection:
        assert connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == "20261206_0012"
