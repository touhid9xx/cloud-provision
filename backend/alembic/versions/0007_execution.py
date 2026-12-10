"""provisioning execution state: started/finished/output/failure columns

Revision ID: 0007_execution
Revises: 0006_provisioning
Create Date: 2026-12-10
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0007_execution"
down_revision: str | None = "0006_provisioning"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "provisioning_requests",
        sa.Column("execution_started_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "provisioning_requests",
        sa.Column("execution_finished_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "provisioning_requests",
        sa.Column("execution_output", sa.String(length=4096), nullable=True),
    )
    op.add_column(
        "provisioning_requests",
        sa.Column("failure_reason", sa.String(length=1024), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("provisioning_requests", "failure_reason")
    op.drop_column("provisioning_requests", "execution_output")
    op.drop_column("provisioning_requests", "execution_finished_at")
    op.drop_column("provisioning_requests", "execution_started_at")
