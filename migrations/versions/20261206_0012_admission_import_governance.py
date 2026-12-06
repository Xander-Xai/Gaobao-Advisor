"""admission import governance: staging, idempotency and publish log

Revision ID: 20261206_0012
Revises: 20261205_0011
Create Date: 2026-12-06

Adds the write-side closed loop for admissions imports. ``admission_scores``
stays the single published truth; nothing here is visible to the existing read
surface until a batch is published by the catalog service.

Four purpose-built tables (not a generic workflow engine):

* ``admission_import_batches``   - one staged import with its state machine.
* ``admission_import_records``   - staged rows + per-row validation issues.
* ``admission_import_requests``  - idempotency key -> request hash -> batch.
* ``admission_publish_log``      - immutable record of each publish attempt.

``operation_audit_logs`` is reused for actor-level audit; no second audit table.

``upgrade`` is idempotent at object granularity: if a table already exists it is
kept, its expected columns are verified, and any missing index is still created
individually. A partially applied revision therefore converges instead of the
whole table being skipped.
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20261206_0012"
down_revision = "20261205_0011"
branch_labels = None
depends_on = None

BATCHES = "admission_import_batches"
RECORDS = "admission_import_records"
REQUESTS = "admission_import_requests"
PUBLISH_LOG = "admission_publish_log"

INDEX_SPECS: dict[str, list[tuple[str, list[str]]]] = {
    BATCHES: [("ix_adm_import_batch_state", ["state", "created_at"])],
    RECORDS: [("ix_adm_import_record_status", ["batch_id", "validation_status"])],
    REQUESTS: [("ix_adm_import_request_hash", ["request_hash"])],
    PUBLISH_LOG: [("ix_adm_publish_log_batch", ["batch_id"])],
}

UNIQUE_SPECS: dict[str, list[tuple[str, list[str]]]] = {
    RECORDS: [("uq_adm_import_record_row", ["batch_id", "row_no"])],
    REQUESTS: [("uq_adm_import_request_key", ["idempotency_key"])],
}


def _batches_columns() -> list[sa.Column]:
    return [
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True, nullable=False),
        sa.Column("title", sa.String(length=200), nullable=True),
        sa.Column("source_note", sa.String(length=500), nullable=True),
        sa.Column("state", sa.String(length=24), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("record_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("valid_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("invalid_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_by", sa.String(length=64), nullable=False),
        sa.Column("validated_by", sa.String(length=64), nullable=True),
        sa.Column("approved_by", sa.String(length=64), nullable=True),
        sa.Column("rejected_by", sa.String(length=64), nullable=True),
        sa.Column("published_by", sa.String(length=64), nullable=True),
        sa.Column("reject_reason", sa.String(length=500), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("validated_at", sa.DateTime(), nullable=True),
        sa.Column("approved_at", sa.DateTime(), nullable=True),
        sa.Column("rejected_at", sa.DateTime(), nullable=True),
        sa.Column("published_at", sa.DateTime(), nullable=True),
    ]


def _records_columns() -> list[sa.Column]:
    return [
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True, nullable=False),
        sa.Column("batch_id", sa.Integer(), sa.ForeignKey(f"{BATCHES}.id"), nullable=False),
        sa.Column("row_no", sa.Integer(), nullable=False),
        sa.Column("school_id", sa.Integer(), nullable=False),
        sa.Column("major_id", sa.Integer(), nullable=True),
        sa.Column("province", sa.String(length=20), nullable=True),
        sa.Column("year", sa.Integer(), nullable=True),
        sa.Column("batch", sa.String(length=20), nullable=True),
        sa.Column("standardized_batch", sa.String(length=20), nullable=True),
        sa.Column("subject_type", sa.String(length=10), nullable=True),
        sa.Column("min_score", sa.Integer(), nullable=True),
        sa.Column("avg_score", sa.Float(), nullable=True),
        sa.Column("max_score", sa.Integer(), nullable=True),
        sa.Column("min_rank", sa.Integer(), nullable=True),
        sa.Column("plan_count", sa.Integer(), nullable=True),
        sa.Column("validation_status", sa.String(length=16), nullable=False),
        sa.Column("issues_json", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("batch_id", "row_no", name="uq_adm_import_record_row"),
    ]


def _requests_columns() -> list[sa.Column]:
    return [
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True, nullable=False),
        sa.Column("idempotency_key", sa.String(length=128), nullable=False),
        sa.Column("request_hash", sa.String(length=64), nullable=False),
        sa.Column("batch_id", sa.Integer(), sa.ForeignKey(f"{BATCHES}.id"), nullable=True),
        sa.Column("actor", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("idempotency_key", name="uq_adm_import_request_key"),
    ]


def _publish_log_columns() -> list[sa.Column]:
    return [
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True, nullable=False),
        sa.Column("batch_id", sa.Integer(), sa.ForeignKey(f"{BATCHES}.id"), nullable=False),
        sa.Column("published_by", sa.String(length=64), nullable=False),
        sa.Column("record_count", sa.Integer(), nullable=False),
        sa.Column("inserted_count", sa.Integer(), nullable=False),
        sa.Column("updated_count", sa.Integer(), nullable=False),
        sa.Column("details_json", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    ]


def _ensure_index(table: str, name: str, columns: list[str]) -> None:
    inspector = sa.inspect(op.get_bind())
    existing = {item["name"]: item for item in inspector.get_indexes(table)}
    current = existing.get(name)
    if current is not None:
        actual = list(current.get("column_names") or [])
        if actual != list(columns):
            raise RuntimeError(
                f"index {name} on {table} exists with unexpected columns {actual}; expected {list(columns)}"
            )
        return
    op.create_index(name, table, columns)


def _ensure_unique(table: str, name: str, columns: list[str]) -> None:
    inspector = sa.inspect(op.get_bind())
    for uc in inspector.get_unique_constraints(table):
        if uc.get("name") == name and list(uc.get("column_names") or []) == list(columns):
            return
    for idx in inspector.get_indexes(table):
        if idx.get("name") == name and idx.get("unique") and list(idx.get("column_names") or []) == list(columns):
            return
    op.create_index(name, table, columns, unique=True)


def _ensure_table(
    table: str,
    columns: list[sa.Column],
    indexes: list[tuple[str, list[str]]],
    uniques: list[tuple[str, list[str]]],
) -> None:
    inspector = sa.inspect(op.get_bind())
    created = table not in set(inspector.get_table_names())
    if created:
        op.create_table(table, *columns)
    else:
        actual_columns = {column["name"] for column in inspector.get_columns(table)}
        # UniqueConstraint entries are not columns; only verify real columns.
        missing = [
            column.name for column in columns if isinstance(column, sa.Column) and column.name not in actual_columns
        ]
        if missing:
            raise RuntimeError(
                f"{table} already exists but is missing expected columns {missing}; "
                "refusing to continue because a partial table cannot be reconciled safely"
            )
        for name, unique_columns in uniques:
            _ensure_unique(table, name, unique_columns)

    for name, index_columns in indexes:
        if created:
            op.create_index(name, table, index_columns)
        else:
            _ensure_index(table, name, index_columns)


def upgrade() -> None:
    specs = [
        (BATCHES, _batches_columns(), INDEX_SPECS[BATCHES], UNIQUE_SPECS.get(BATCHES, [])),
        (RECORDS, _records_columns(), INDEX_SPECS[RECORDS], UNIQUE_SPECS.get(RECORDS, [])),
        (REQUESTS, _requests_columns(), INDEX_SPECS[REQUESTS], UNIQUE_SPECS.get(REQUESTS, [])),
        (PUBLISH_LOG, _publish_log_columns(), INDEX_SPECS[PUBLISH_LOG], UNIQUE_SPECS.get(PUBLISH_LOG, [])),
    ]
    for table, columns, indexes, uniques in specs:
        _ensure_table(table, columns, indexes, uniques)


def downgrade() -> None:
    existing = set(sa.inspect(op.get_bind()).get_table_names())
    for table in (PUBLISH_LOG, REQUESTS, RECORDS, BATCHES):
        if table in existing:
            op.drop_table(table)
