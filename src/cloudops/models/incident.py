import uuid
from datetime import UTC, datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from cloudops.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class Incident(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "incidents"

    service_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("services.id", ondelete="RESTRICT"),
        nullable=False,
    )

    assigned_to: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    correlation_key: Mapped[str | None] = mapped_column(
        String(150),
        nullable=True,
    )

    title: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
    )

    description: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    severity: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
    )

    status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="OPEN",
        server_default=text("'OPEN'"),
    )

    opened_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
        server_default=text("now()"),
    )

    acknowledged_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    resolved_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    closed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    __table_args__ = (
        UniqueConstraint(
            "id",
            "service_id",
            name="uq_incidents_id_service_id",
        ),
        CheckConstraint(
            "severity IN ('LOW', 'MEDIUM', 'HIGH', 'CRITICAL')",
            name="severity",
        ),
        CheckConstraint(
            "status IN ('OPEN', 'ACKNOWLEDGED', 'INVESTIGATING', 'RESOLVED', 'CLOSED')",
            name="status",
        ),
        Index(
            "ix_incidents_opened_at",
            text("opened_at DESC"),
            text("id DESC"),
        ),
        Index(
            "ix_incidents_service_opened_at",
            "service_id",
            text("opened_at DESC"),
            text("id DESC"),
        ),
        Index(
            "ix_incidents_service_resolved_at",
            "service_id",
            "resolved_at",
            postgresql_where=text("resolved_at IS NOT NULL"),
        ),
        CheckConstraint(
            """
            (
                status = 'OPEN'
                AND acknowledged_at IS NULL
                AND resolved_at IS NULL
                AND closed_at IS NULL
            )
            OR (
                status IN ('ACKNOWLEDGED', 'INVESTIGATING')
                AND acknowledged_at IS NOT NULL
                AND resolved_at IS NULL
                AND closed_at IS NULL
            )
            OR (
                status = 'RESOLVED'
                AND resolved_at IS NOT NULL
                AND closed_at IS NULL
            )
            OR (
                status = 'CLOSED'
                AND resolved_at IS NOT NULL
                AND closed_at IS NOT NULL
            )
            """,
            name="lifecycle_timestamps",
        ),
        CheckConstraint(
            "acknowledged_at IS NULL OR resolved_at IS NULL "
            "OR resolved_at >= acknowledged_at",
            name="resolved_at_order",
        ),
        CheckConstraint(
            "resolved_at IS NULL OR closed_at IS NULL "
            "OR closed_at >= resolved_at",
            name="closed_at_order",
        ),
        Index(
            "uq_incidents_active_correlation",
            "service_id",
            "correlation_key",
            unique=True,
            postgresql_where=text(
                """
                correlation_key IS NOT NULL
                AND status IN ('OPEN', 'ACKNOWLEDGED', 'INVESTIGATING')
                """
            ),
        ),
    )