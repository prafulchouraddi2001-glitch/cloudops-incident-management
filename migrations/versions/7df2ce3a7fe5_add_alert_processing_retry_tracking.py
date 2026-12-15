
"""add alert processing retry tracking

Revision ID: 7df2ce3a7fe5
Revises: 8558a0c38191
Create Date: 2026-12-07 11:06:12.464722

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "7df2ce3a7fe5"
down_revision: str | Sequence[str] | None = "8558a0c38191"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add durable alert processing retry tracking."""

    op.add_column(
        "alerts",
        sa.Column(
            "retry_count",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
    )

    op.add_column(
        "alerts",
        sa.Column(
            "next_retry_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
    )

    op.add_column(
        "alerts",
        sa.Column(
            "last_error",
            sa.Text(),
            nullable=True,
        ),
    )

    op.create_check_constraint(
        "retry_count_non_negative",
        "alerts",
        "retry_count >= 0",
    )

    op.create_check_constraint(
        "retry_schedule_status",
        "alerts",
        """
        (
            processing_status = 'PENDING'
            OR next_retry_at IS NULL
        )
        """,
    )

    op.create_index(
        "ix_alerts_pending_retry",
        "alerts",
        ["next_retry_at", "received_at", "id"],
        postgresql_where=sa.text(
            """
            processing_status = 'PENDING'
            AND resolved_at IS NULL
            """
        ),
    )


def downgrade() -> None:
    """Remove alert processing retry tracking."""

    op.drop_index(
        "ix_alerts_pending_retry",
        table_name="alerts",
    )

    op.drop_constraint(
        "retry_schedule_status",
        "alerts",
        type_="check",
    )

    op.drop_constraint(
        "retry_count_non_negative",
        "alerts",
        type_="check",
    )

    op.drop_column("alerts", "last_error")
    op.drop_column("alerts", "next_retry_at")
    op.drop_column("alerts", "retry_count")
