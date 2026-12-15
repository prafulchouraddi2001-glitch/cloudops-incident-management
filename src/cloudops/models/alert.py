
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from cloudops.models.base import Base, UUIDPrimaryKeyMixin


class Alert(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "alerts"

    service_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("services.id", ondelete="RESTRICT"),
        nullable=False,
    )

    integration_id: Mapped[uuid.UUID | None] = mapped_column(
        nullable=True,
    )

    incident_id: Mapped[uuid.UUID | None] = mapped_column(
        nullable=True,
    )

    health_check_config_id: Mapped[uuid.UUID | None] = mapped_column(
        nullable=True,
    )

    health_check_result_id: Mapped[uuid.UUID | None] = mapped_column(
        nullable=True,
    )

    resolved_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    source_type: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
    )

    external_event_id: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
    )

    severity: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
    )

    title: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
    )

    payload: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
    )

    processing_status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="PENDING",
        server_default=text("'PENDING'"),
    )

    retry_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=text("0"),
    )

    next_retry_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    last_error: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
        server_default=text("now()"),
    )

    processed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    __table_args__ = (
        ForeignKeyConstraint(
            ["integration_id", "service_id"],
            ["alert_integrations.id", "alert_integrations.service_id"],
            name="fk_alerts_integration_service",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["incident_id", "service_id"],
            ["incidents.id", "incidents.service_id"],
            name="fk_alerts_incident_service",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            """
            (source_type = 'INTERNAL' AND integration_id IS NULL)
            OR
            (source_type = 'EXTERNAL' AND integration_id IS NOT NULL)
            """,
            name="source_integration",
        ),
        Index(
            "ix_alerts_unresolved_health_check_config_received",
            "health_check_config_id",
            "received_at",
            postgresql_where=text("resolved_at IS NULL"),
        ),
        CheckConstraint(
            """
            (
                health_check_config_id IS NULL
                AND health_check_result_id IS NULL
            )
            OR
            (
                health_check_config_id IS NOT NULL
                AND health_check_result_id IS NOT NULL
                AND source_type = 'INTERNAL'
            )
            """,
            name="health_check_references",
        ),
        CheckConstraint(
            "source_type IN ('INTERNAL', 'EXTERNAL')",
            name="source_type",
        ),
        CheckConstraint(
            "severity IN ('LOW', 'MEDIUM', 'HIGH', 'CRITICAL')",
            name="severity",
        ),
        CheckConstraint(
            "processing_status IN ('PENDING', 'PROCESSING', 'PROCESSED', 'FAILED')",
            name="processing_status",
        ),
        CheckConstraint(
            """
            (
                processing_status IN ('PENDING', 'PROCESSING')
                AND processed_at IS NULL
            )
            OR
            (
                processing_status IN ('PROCESSED', 'FAILED')
                AND processed_at IS NOT NULL
            )
            """,
            name="processed_at_consistency",
        ),
        CheckConstraint(
            "retry_count >= 0",
            name="retry_count_non_negative",
        ),
        CheckConstraint(
            """
            (
                processing_status = 'PENDING'
                OR next_retry_at IS NULL
            )
            """,
            name="retry_schedule_status",
        ),
        Index(
            "uq_alerts_integration_external_event",
            "integration_id",
            "external_event_id",
            unique=True,
            postgresql_where=text(
                "integration_id IS NOT NULL AND external_event_id IS NOT NULL"
            ),
        ),
        Index(
            "ix_alerts_pending_retry",
            "next_retry_at",
            "received_at",
            "id",
            postgresql_where=text(
                """
                processing_status = 'PENDING'
                AND resolved_at IS NULL
                """
            ),
        ),
        ForeignKeyConstraint(
            ["health_check_config_id", "service_id"],
            ["health_check_configs.id", "health_check_configs.service_id"],
            name="fk_alerts_health_check_config_service",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["health_check_result_id", "service_id"],
            ["health_check_results.id", "health_check_results.service_id"],
            name="fk_alerts_health_check_result_service",
            ondelete="RESTRICT",
        ),
        UniqueConstraint(
            "health_check_result_id",
            name="uq_alerts_health_check_result_id",
        ),
    )
