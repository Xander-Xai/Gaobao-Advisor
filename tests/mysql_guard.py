"""Safety guard for destructive MySQL integration tests.

A database is considered disposable only when both conditions hold:

1. the URL database name matches the dedicated test naming convention; and
2. the database is empty, or already contains our ownership marker table.

The marker is created by the test suite itself. A non-empty database without
the marker is rejected before any DROP/CREATE. This prevents a mis-pointed
``MYSQL_TEST_URL`` from deleting a business schema even if its name contains
"test".
"""

from __future__ import annotations

import os
import re
from urllib.parse import urlsplit

from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine, make_url

MARKER_TABLE = "_gaobao_test_ownership"
EXPECTED_OWNER = "gaobao-test-suite"
EXTRA_OWNED_TABLES = frozenset({MARKER_TABLE, "alembic_version"})
_TEST_DB_RE = re.compile(r"(?:^|[_-])test(?:$|[_-])", re.IGNORECASE)


def _database_name(url: str) -> str:
    return urlsplit(url).path.lstrip("/").split("/", 1)[0].split("?", 1)[0]


def project_tables() -> frozenset[str]:
    from db.models import Base
    from db.schema_contract import ALL_TABLES

    return frozenset(Base.metadata.tables) | frozenset(ALL_TABLES) | EXTRA_OWNED_TABLES


def assert_engine_target(engine: Engine, url: str) -> None:
    expected = make_url(url)
    actual = engine.url
    if actual.get_backend_name() != expected.get_backend_name():
        raise RuntimeError(
            f"refusing destructive test: connection backend {actual.get_backend_name()!r} "
            f"does not match {expected.get_backend_name()!r}"
        )
    if actual.database != expected.database:
        raise RuntimeError(
            f"refusing destructive test: connection database {actual.database!r} does not match {expected.database!r}"
        )
    if (actual.host or "") != (expected.host or ""):
        raise RuntimeError(
            f"refusing destructive test: connection host {actual.host!r} does not match {expected.host!r}"
        )
    if (actual.port or 3306) != (expected.port or 3306):
        raise RuntimeError(
            f"refusing destructive test: connection port {actual.port!r} does not match {expected.port!r}"
        )


def assert_only_owned_tables(
    engine: Engine,
    *,
    allowed_tables: frozenset[str] | set[str] | None = None,
) -> None:
    allowed = project_tables() if allowed_tables is None else frozenset(allowed_tables)
    unknown = set(inspect(engine).get_table_names()) - allowed
    if unknown:
        raise RuntimeError(
            f"refusing destructive test: database contains assets outside test ownership: {sorted(unknown)}"
        )


def assert_safe_test_url(url: str) -> None:
    if not url:
        raise RuntimeError("MYSQL_TEST_URL is empty; refusing destructive test")
    if not url.startswith(("mysql://", "mysql+pymysql://")):
        raise RuntimeError("MYSQL_TEST_URL must be a MySQL URL")
    name = _database_name(url)
    if not _TEST_DB_RE.search(name):
        raise RuntimeError(f"refusing destructive test on non-test database name: {name!r}")
    production = os.getenv("DATABASE_URL", "").strip()
    if production and production == url:
        raise RuntimeError("MYSQL_TEST_URL must not equal DATABASE_URL; refusing destructive test")


def validate_test_marker(engine: Engine, *, expected_owner: str = EXPECTED_OWNER) -> None:
    """Validate the marker's schema and exact ownership record.

    A same-named table is not enough: a mis-pointed database can contain a
    forged/old marker. Require exactly one row with id=1 and the expected owner.
    """
    columns = {column["name"] for column in inspect(engine).get_columns(MARKER_TABLE)}
    if columns != {"id", "owner"}:
        raise RuntimeError(f"refusing destructive test: {MARKER_TABLE} has unexpected columns {sorted(columns)}")
    with engine.connect() as connection:
        rows = connection.execute(text(f"SELECT id, owner FROM {MARKER_TABLE}")).all()
    if len(rows) != 1 or rows[0][0] != 1 or rows[0][1] != expected_owner:
        raise RuntimeError(
            f"refusing destructive test: {MARKER_TABLE} ownership mismatch (expected id=1 owner={expected_owner!r})"
        )


def ensure_test_database(
    engine: Engine,
    url: str,
    *,
    expected_owner: str = EXPECTED_OWNER,
    verify_target: bool = True,
    allowed_tables: frozenset[str] | set[str] | None = None,
) -> None:
    """Validate ownership and create the marker on an empty test database."""
    assert_safe_test_url(url)
    if verify_target:
        assert_engine_target(engine, url)
    tables = set(inspect(engine).get_table_names())
    if MARKER_TABLE in tables:
        validate_test_marker(engine, expected_owner=expected_owner)
        assert_only_owned_tables(engine, allowed_tables=allowed_tables)
        return
    if tables:
        raise RuntimeError(
            f"refusing destructive test: database {_database_name(url)!r} is non-empty "
            f"and has no {MARKER_TABLE} ownership marker"
        )
    with engine.begin() as connection:
        connection.execute(text(f"CREATE TABLE {MARKER_TABLE} (id INTEGER PRIMARY KEY, owner VARCHAR(64) NOT NULL)"))
        connection.execute(text(f"INSERT INTO {MARKER_TABLE} (id, owner) VALUES (1, '{expected_owner}')"))
