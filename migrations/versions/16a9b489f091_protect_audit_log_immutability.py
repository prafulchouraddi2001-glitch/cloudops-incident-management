"""protect audit log immutability

Revision ID: 16a9b489f091
Revises: a73f8baa2a17
Create Date: 2026-12-09 07:53:35.009003

"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "16a9b489f091"
down_revision: str | Sequence[str] | None = "a73f8baa2a17"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Prevent updates and deletions of audit log records."""
    op.execute(
        """
        CREATE OR REPLACE FUNCTION prevent_audit_log_mutation()
        RETURNS TRIGGER
        LANGUAGE plpgsql
        AS $$
        BEGIN
            RAISE EXCEPTION 'Audit log records cannot be modified or deleted.'
                USING ERRCODE = '55000';
        END;
        $$;
        """
    )

    op.execute(
        """
        CREATE TRIGGER trg_audit_logs_immutable
        BEFORE UPDATE OR DELETE ON audit_logs
        FOR EACH ROW
        EXECUTE FUNCTION prevent_audit_log_mutation();
        """
    )


def downgrade() -> None:
    """Remove audit log immutability protection."""
    op.execute(
        """
        DROP TRIGGER IF EXISTS trg_audit_logs_immutable
        ON audit_logs;
        """
    )

    op.execute(
        """
        DROP FUNCTION IF EXISTS prevent_audit_log_mutation();
        """
    )