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

Existing duplicates are rejected explicitly instead of being silently
collapsed: those are real data-quality defects that need review. The check is
deliberately broad (grouped by ``COALESCE(major_id, 0)``) so it catches both
school-level (``major_id IS NULL``) and non-NULL-major duplicate business keys.
Run ``scripts/admissions_duplicate_audit.py`` to inspect them read-only before
deciding on a manual merge.

The index existence check is definition-aware. An index that happens to reuse
the same name but is not ``UNIQUE`` or does not cover
``(school_id, province, year, batch, subject_type, COALESCE(major_id, 0))`` in
that order is rejected with an explicit error instead of being trusted by name.
"""

from __future__ import annotations

import re

from alembic import op
from sqlalchemy import inspect, text

revision = "20261206_0013"
down_revision = "20261206_0012"
branch_labels = None
depends_on = None

TABLE = "admission_scores"
INDEX = "uq_admission_score_null_major"
KEY_PARTS = ["school_id", "province", "year", "batch", "subject_type"]
EXPRESSION_KEY = "COALESCE(major_id, 0)"
EXPECTED_PARTS = [*KEY_PARTS, EXPRESSION_KEY]

_DUPLICATE_PROBE = text(
    f"""
    SELECT {", ".join(KEY_PARTS)}, {EXPRESSION_KEY} AS major_key, COUNT(*) AS duplicate_count
    FROM {TABLE}
    GROUP BY {", ".join(KEY_PARTS)}, {EXPRESSION_KEY}
    HAVING COUNT(*) > 1
    LIMIT 5
    """
)


def _normalize_part(value: str) -> str:
    value = value.strip()
    for char in ("`", '"', "[", "]"):
        value = value.replace(char, "")
    value = re.sub(r"\s+", "", value)
    return value.lower()


def _strip_outer_parentheses(value: str) -> str:
    value = value.strip()
    while value.startswith("(") and value.endswith(")"):
        depth = 0
        encloses_all = True
        for position, char in enumerate(value):
            if char == "(":
                depth += 1
            elif char == ")":
                depth -= 1
                if depth == 0 and position != len(value) - 1:
                    encloses_all = False
                    break
        if depth != 0 or not encloses_all:
            break
        value = value[1:-1].strip()
    return value


def _split_sql_list(inner: str) -> list[str]:
    parts: list[str] = []
    buffer: list[str] = []
    depth = 0
    quote: str | None = None
    for char in inner:
        if quote is not None:
            buffer.append(char)
            if char == quote:
                quote = None
            continue
        if char in ("'", '"'):
            quote = char
            buffer.append(char)
        elif char == "(":
            depth += 1
            buffer.append(char)
        elif char == ")":
            depth -= 1
            buffer.append(char)
        elif char == "," and depth == 0:
            parts.append("".join(buffer).strip())
            buffer = []
        else:
            buffer.append(char)
    if buffer:
        parts.append("".join(buffer).strip())
    return [part for part in parts if part]


def _extract_index_columns(sql: str) -> str | None:
    match = re.search(r"\bON\b\s+[^(]+?\(", sql, re.IGNORECASE)
    if match is None:
        return None
    start = sql.find("(", match.start())
    depth = 0
    quote: str | None = None
    for position in range(start, len(sql)):
        char = sql[position]
        if quote is not None:
            if char == quote:
                quote = None
            continue
        if char in ("'", '"'):
            quote = char
        elif char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
            if depth == 0:
                return sql[start + 1 : position]
    return None


def _describe_mysql_index(bind) -> dict | None:
    rows = bind.execute(
        text(
            "SELECT SEQ_IN_INDEX, COLUMN_NAME, EXPRESSION, NON_UNIQUE"
            " FROM information_schema.statistics"
            " WHERE table_schema = DATABASE() AND table_name = :table AND index_name = :name"
            " ORDER BY SEQ_IN_INDEX"
        ),
        {"table": TABLE, "name": INDEX},
    ).all()
    if not rows:
        return None
    parts = [column or expression or "" for _seq, column, expression, _non_unique in rows]
    return {
        "unique": all(int(non_unique) == 0 for _seq, _column, _expression, non_unique in rows),
        "parts": parts,
        "source": "mysql.information_schema",
    }


def _describe_sqlite_index(bind) -> dict | None:
    row = bind.execute(
        text("SELECT sql FROM sqlite_master WHERE type = 'index' AND name = :name"),
        {"name": INDEX},
    ).first()
    if row is None:
        return None
    sql = row[0] or ""
    inner = _extract_index_columns(sql)
    parts = _split_sql_list(inner) if inner is not None else []
    return {
        "unique": bool(re.match(r"\s*CREATE\s+UNIQUE\s+INDEX", sql, re.IGNORECASE)),
        "parts": parts,
        "source": "sqlite.sqlite_master",
        "sql": sql,
    }


def _describe_index(bind) -> dict | None:
    dialect = bind.dialect.name
    if dialect == "mysql":
        return _describe_mysql_index(bind)
    if dialect == "sqlite":
        return _describe_sqlite_index(bind)

    indexes = {item["name"]: item for item in inspect(bind).get_indexes(TABLE)}
    current = indexes.get(INDEX)
    if current is None:
        return None
    return {
        "unique": bool(current.get("unique")),
        "parts": list(current.get("column_names") or []),
        "source": "inspector",
    }


def _assert_expected_definition(found: dict) -> None:
    actual = [_normalize_part(_strip_outer_parentheses(part)) for part in found["parts"]]
    expected = [_normalize_part(part) for part in EXPECTED_PARTS]
    if found["unique"] and actual == expected:
        return
    raise RuntimeError(
        f"cannot use {INDEX} on {TABLE}: an index with this name exists but its definition is wrong. "
        f"expected UNIQUE ({', '.join(KEY_PARTS)}, ({EXPRESSION_KEY})); "
        f"found unique={found['unique']} parts={found['parts']!r} (via {found.get('source')}). "
        "Resolve the index manually before rerunning the migration."
    )


def _reject_existing_duplicates(bind) -> None:
    duplicates = bind.execute(_DUPLICATE_PROBE).all()
    if not duplicates:
        return
    detail = "; ".join(
        f"school_id={row[0]} province={row[1]!r} year={row[2]} batch={row[3]!r} "
        f"subject_type={row[4]!r} major_key={row[5]} count={row[6]}"
        for row in duplicates
    )
    raise RuntimeError(
        f"cannot add {INDEX}: {TABLE} already contains duplicate school-level rows and other "
        f"duplicate business keys that would violate the new unique key. This check groups by "
        f"COALESCE(major_id, 0), so it covers both NULL-major (school-level) and non-NULL-major "
        f"duplicates. Do not delete rows blindly: inspect them read-only with "
        f"`python scripts/admissions_duplicate_audit.py --db-url <URL> --json [--plan plan.json]`, "
        f"merge them manually, then rerun the migration. Offending groups: {detail}"
    )


def _create_index_sql() -> str:
    key_parts = ", ".join(KEY_PARTS)
    return f"CREATE UNIQUE INDEX {INDEX} ON {TABLE} ({key_parts}, ({EXPRESSION_KEY}))"


def upgrade() -> None:
    bind = op.get_bind()
    existing = _describe_index(bind)
    if existing is not None:
        _assert_expected_definition(existing)
        return
    _reject_existing_duplicates(bind)
    bind.execute(text(_create_index_sql()))


def downgrade() -> None:
    bind = op.get_bind()
    if _describe_index(bind) is None:
        return
    op.drop_index(INDEX, table_name=TABLE)
