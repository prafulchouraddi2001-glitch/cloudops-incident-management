"""add health check execution leases

Revision ID: bf331eb533f1
Revises: efe53ff0d7f9
Create Date: 2026-12-06 18:31:45.290548

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "bf331eb533f1"
down_revision: str | Sequence[str] | None = "efe53ff0d7f9"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "health_check_configs",
        sa.Column("execution_lease_token", sa.Uuid(), nullable=True),
    )
    op.add_column(
        "health_check_configs",
        sa.Column(
            "execution_lease_until",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
    )

    op.create_check_constraint(
        "ck_health_check_configs_execution_lease_pair",
        "health_check_configs",
        """
        (execution_lease_token IS NULL AND execution_lease_until IS NULL)
        OR
        (execution_lease_token IS NOT NULL AND execution_lease_until IS NOT NULL)
        """,
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint(
        "ck_health_check_configs_execution_lease_pair",
        "health_check_configs",
        type_="check",
    )
    op.drop_column("health_check_configs", "execution_lease_until")
    op.drop_column("health_check_configs", "execution_lease_token")
