"""enforce uniqueness for school-level (NULL major_id) admission scores

Revision ID: 20261206_0013
Revises: 20261206_0012
Create Date: 2026-12-06

``admission_scores.major_id`` is nullable: rows with ``major_id IS NULL`` are
school-level scores. The legacy ``uq_admission_score`` unique constraint
includes ``major_id``, but MySQL (like SQLite) treats NULLs as distinct, so that
constraint does not dedupe school-level rows and ``INSERT ... ON DUPLICATE KEY
UPDATE`` inserts a fresh row on every republish.

This migration adds a functional unique index that folds the nullable
``major_id`` into a non-NULL value (``COALESCE(major_id, 0)``) before comparing,
so school-level rows conflict on their real business key and the Java upsert
works without any NULL special-casing.

Existing duplicate school-level rows are rejected explicitly instead of being
silently collapsed: those are real data-quality defects that need review.
"""

from __future__ import annotations

from alembic import op
from sqlalchemy import text

revision = "20261206_0013"
down_revision = "20261206_0012"
branch_labels = None
depends_on = None

TABLE = "admission_scores"
INDEX = "uq_admission_score_null_major"
KEY_PARTS = ["school_id", "province", "year", "batch", "subject_type"]
EXPRESSION_KEY = "COALESCE(major_id, 0)"

_DUPLICATE_PROBE = text(
    f"""
    SELECT {", ".join(KEY_PARTS)}, {EXPRESSION_KEY} AS major_key, COUNT(*) AS duplicate_count
    FROM {TABLE}
    GROUP BY {", ".join(KEY_PARTS)}, {EXPRESSION_KEY}
    HAVING COUNT(*) > 1
    LIMIT 5
    """
)


def _index_exists(bind) -> bool:
    dialect = bind.dialect.name
    if dialect == "mysql":
        found = bind.execute(
            text(
                "SELECT 1 FROM information_schema.statistics"
                " WHERE table_schema = DATABASE() AND table_name = :table AND index_name = :name"
                " LIMIT 1"
            ),
            {"table": TABLE, "name": INDEX},
        ).first()
        return found is not None
    if dialect == "sqlite":
        found = bind.execute(
            text("SELECT 1 FROM sqlite_master WHERE type = 'index' AND name = :name LIMIT 1"),
            {"name": INDEX},
        ).first()
        return found is not None
    # Fallback for any other backend Alembic may be pointed at.
    from sqlalchemy import inspect

    return INDEX in {item["name"] for item in inspect(bind).get_indexes(TABLE)}


def _reject_existing_duplicates(bind) -> None:
    duplicates = bind.execute(_DUPLICATE_PROBE).all()
    if duplicates:
        detail = "; ".join(
            f"school_id={row[0]} province={row[1]!r} year={row[2]} batch={row[3]!r} "
            f"subject_type={row[4]!r} major_key={row[5]} count={row[6]}"
            for row in duplicates
        )
        raise RuntimeError(
            f"cannot add {INDEX}: {TABLE} already contains duplicate school-level rows that would "
            f"violate the new unique key; resolve them manually before migrating ({detail})"
        )


def _create_index_sql() -> str:
    key_parts = ", ".join(KEY_PARTS)
    return f"CREATE UNIQUE INDEX {INDEX} ON {TABLE} ({key_parts}, ({EXPRESSION_KEY}))"


def upgrade() -> None:
    bind = op.get_bind()
    if _index_exists(bind):
        return
    _reject_existing_duplicates(bind)
    bind.execute(text(_create_index_sql()))


def downgrade() -> None:
    bind = op.get_bind()
    if not _index_exists(bind):
        return
    op.drop_index(INDEX, table_name=TABLE)
