"""rename health check execution lease constraint

Revision ID: 90970f69dfae
Revises: bf331eb533f1
"""

from collections.abc import Sequence

from alembic import op

revision: str = "90970f69dfae"
down_revision: str | Sequence[str] | None = "bf331eb533f1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE health_check_configs
        RENAME CONSTRAINT
        ck_health_check_configs_ck_health_check_configs_executi_a65b
        TO ck_health_check_configs_execution_lease_pair
        """
    )


def downgrade() -> None:
    op.execute(
        """
        ALTER TABLE health_check_configs
        RENAME CONSTRAINT
        ck_health_check_configs_execution_lease_pair
        TO ck_health_check_configs_ck_health_check_configs_executi_a65b
        """
    )
