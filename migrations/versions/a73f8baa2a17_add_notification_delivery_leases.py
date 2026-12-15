"""add notification delivery leases

Revision ID: a73f8baa2a17
Revises: c2c0feeab2c8
Create Date: 2026-12-09 03:23:11.962210

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = 'a73f8baa2a17'
down_revision: str | Sequence[str] | None = 'c2c0feeab2c8'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "notification_deliveries",
        sa.Column(
            "locked_until",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
    )

    op.add_column(
        "notification_deliveries",
        sa.Column(
            "lock_token",
            sa.UUID(),
            nullable=True,
        ),
    )

    op.create_index(
        "ix_notification_deliveries_processing_lease",
        "notification_deliveries",
        ["locked_until"],
        unique=False,
        postgresql_where=sa.text(
            "delivery_status = 'PROCESSING'"
        ),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(
        "ix_notification_deliveries_processing_lease",
        table_name="notification_deliveries",
        postgresql_where=sa.text(
            "delivery_status = 'PROCESSING'"
        ),
    )

    op.drop_column(
        "notification_deliveries",
        "lock_token",
    )

    op.drop_column(
        "notification_deliveries",
        "locked_until",
    )