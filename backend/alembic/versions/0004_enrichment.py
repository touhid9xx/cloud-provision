"""enrichments + findings: derived pipeline records for received events

Revision ID: 0004_enrichment
Revises: 0003_outbox
Create Date: 2026-12-10

One enrichment per event (unique event_id); findings hang off the
enrichment that warranted them and are scanned by (status, created_at).
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0004_enrichment"
down_revision: str | None = "0003_outbox"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "enrichments",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("event_id", sa.Uuid(), nullable=False),
        sa.Column("enricher", sa.String(length=64), nullable=False),
        sa.Column("summary", sa.String(length=1024), nullable=False),
        sa.Column("indicators", sa.JSON(), nullable=False),
        sa.Column("signals", sa.JSON(), nullable=False),
        sa.Column("risk_score", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name="enrichments_pkey"),
        sa.UniqueConstraint("event_id", name="enrichments_event_key"),
    )
    op.create_table(
        "findings",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("event_id", sa.Uuid(), nullable=False),
        sa.Column("enrichment_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.String(length=512), nullable=False),
        sa.Column("severity", sa.String(length=16), nullable=False),
        sa.Column("description", sa.String(length=2048), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name="findings_pkey"),
    )
    op.create_index(
        "ix_findings_status_created", "findings", ["status", "created_at"], unique=False
    )


def downgrade() -> None:
    op.drop_index("ix_findings_status_created", table_name="findings")
    op.drop_table("findings")
    op.drop_table("enrichments")
