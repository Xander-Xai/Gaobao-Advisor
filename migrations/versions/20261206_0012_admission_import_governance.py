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
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "20261206_0012"
down_revision = "20261205_0011"
branch_labels = None
depends_on = None

BATCHES = "admission_import_batches"
RECORDS = "admission_import_records"
REQUESTS = "admission_import_requests"
PUBLISH_LOG = "admission_publish_log"


def upgrade() -> None:
    existing = set(inspect(op.get_bind()).get_table_names())

    if BATCHES not in existing:
        op.create_table(
            BATCHES,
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
        )
        op.create_index("ix_adm_import_batch_state", BATCHES, ["state", "created_at"])

    if RECORDS not in existing:
        op.create_table(
            RECORDS,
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
        )
        op.create_index("ix_adm_import_record_status", RECORDS, ["batch_id", "validation_status"])

    if REQUESTS not in existing:
        op.create_table(
            REQUESTS,
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True, nullable=False),
            sa.Column("idempotency_key", sa.String(length=128), nullable=False),
            sa.Column("request_hash", sa.String(length=64), nullable=False),
            sa.Column("batch_id", sa.Integer(), sa.ForeignKey(f"{BATCHES}.id"), nullable=True),
            sa.Column("actor", sa.String(length=64), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.UniqueConstraint("idempotency_key", name="uq_adm_import_request_key"),
        )
        op.create_index("ix_adm_import_request_hash", REQUESTS, ["request_hash"])

    if PUBLISH_LOG not in existing:
        op.create_table(
            PUBLISH_LOG,
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True, nullable=False),
            sa.Column("batch_id", sa.Integer(), sa.ForeignKey(f"{BATCHES}.id"), nullable=False),
            sa.Column("published_by", sa.String(length=64), nullable=False),
            sa.Column("record_count", sa.Integer(), nullable=False),
            sa.Column("inserted_count", sa.Integer(), nullable=False),
            sa.Column("updated_count", sa.Integer(), nullable=False),
            sa.Column("details_json", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
        )
        op.create_index("ix_adm_publish_log_batch", PUBLISH_LOG, ["batch_id"])


def downgrade() -> None:
    existing = set(inspect(op.get_bind()).get_table_names())
    for table in (PUBLISH_LOG, REQUESTS, RECORDS, BATCHES):
        if table in existing:
            op.drop_table(table)
