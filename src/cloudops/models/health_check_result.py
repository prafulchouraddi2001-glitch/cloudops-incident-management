
import uuid
from datetime import UTC, datetime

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
from sqlalchemy.orm import Mapped, mapped_column

from cloudops.models.base import Base, UUIDPrimaryKeyMixin


class HealthCheckResult(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "health_check_results"

    config_id: Mapped[uuid.UUID | None] = mapped_column(
        nullable=True,
    )

    service_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("services.id", ondelete="RESTRICT"),
        nullable=False,
    )

    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
    )

    response_time_ms: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    http_status_code: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    error_message: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    checked_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
        server_default=text("now()"),
    )

    __table_args__ = (
        ForeignKeyConstraint(
            ["config_id", "service_id"],
            ["health_check_configs.id", "health_check_configs.service_id"],
            name="fk_health_check_results_config_service",
            ondelete="SET NULL (config_id)",
        ),
        Index(
            "ix_health_check_results_service_checked_at",
            "service_id",
            text("checked_at DESC"),
            text("id DESC"),
        ),
        CheckConstraint(
            "status IN ('SUCCESS', 'FAILURE', 'TIMEOUT')",
            name="status",
        ),
        CheckConstraint(
            "response_time_ms IS NULL OR response_time_ms >= 0",
            name="response_time_ms",
        ),
        CheckConstraint(
            "http_status_code IS NULL OR http_status_code BETWEEN 100 AND 599",
            name="http_status_code",
        ),
        UniqueConstraint(
            "id",
            "service_id",
            name="uq_health_check_results_id_service_id",
        ),
    )
