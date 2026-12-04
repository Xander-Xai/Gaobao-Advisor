"""Opt-in semantic long-term memory entries.

Revision ID: 20261205_0011
Revises: 20261127_0010

Adds one table that shares the existing ``user_memory_vaults`` identity. It does
not create a second user/token system.
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20261205_0011"
down_revision = "20261127_0010"
branch_labels = None
depends_on = None

TABLE = "semantic_memory_entries"


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.has_table(bind, TABLE):
        return
    op.create_table(
        TABLE,
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("vault_id", sa.String(length=32), sa.ForeignKey("user_memory_vaults.id"), nullable=False),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("slot_key", sa.String(length=32), nullable=True),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("text_sha256", sa.String(length=64), nullable=False),
        sa.Column("embedding", sa.LargeBinary(), nullable=False),
        sa.Column("embedding_dim", sa.Integer(), nullable=False),
        sa.Column("embedding_model", sa.String(length=64), nullable=False),
        sa.Column("source", sa.String(length=24), nullable=False),
        sa.Column("trust", sa.String(length=16), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("vault_id", "text_sha256", name="uq_sem_mem_vault_text"),
        sa.UniqueConstraint("vault_id", "kind", "slot_key", name="uq_sem_mem_vault_slot"),
    )
    op.create_index("ix_sem_mem_vault_expiry", TABLE, ["vault_id", "expires_at"])
    op.create_index("ix_sem_mem_vault_kind", TABLE, ["vault_id", "kind"])


def downgrade() -> None:
    bind = op.get_bind()
    if not bind.dialect.has_table(bind, TABLE):
        return
    op.drop_table(TABLE)
