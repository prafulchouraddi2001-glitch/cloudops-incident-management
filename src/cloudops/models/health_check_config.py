import uuid
from datetime import UTC, datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    text,
    true,
)
from sqlalchemy.orm import Mapped, mapped_column

from cloudops.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class HealthCheckConfig(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "health_check_configs"

    service_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("services.id", ondelete="RESTRICT"),
        nullable=False,
    )

    name: Mapped[str] = mapped_column(
        String(150),
        nullable=False,
    )

    correlation_key: Mapped[str | None] = mapped_column(
        String(150),
        nullable=True,
    )

    endpoint_path: Mapped[str] = mapped_column(
        String(2048),
        nullable=False,
    )

    http_method: Mapped[str] = mapped_column(
        String(10),
        nullable=False,
        default="GET",
        server_default=text("'GET'"),
    )

    expected_status_code: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=200,
        server_default=text("200"),
    )

    interval_seconds: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    timeout_seconds: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    failure_threshold: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=3,
        server_default=text("3"),
    )

    consecutive_failure_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=text("0"),
    )

    is_enabled: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=true(),
    )

    next_execution_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
        server_default=text("now()"),
    )

    execution_lease_token: Mapped[uuid.UUID | None] = mapped_column(
        nullable=True,
    )

    execution_lease_until: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    __table_args__ = (
        UniqueConstraint("id", "service_id"),
        UniqueConstraint("service_id", "name"),
        CheckConstraint("http_method IN ('GET', 'HEAD')", name="http_method"),
        CheckConstraint(
            "expected_status_code BETWEEN 100 AND 599",
            name="expected_status_code",
        ),
        CheckConstraint("interval_seconds > 0", name="interval_seconds"),
        CheckConstraint("timeout_seconds > 0", name="timeout_seconds"),
        CheckConstraint("failure_threshold > 0", name="failure_threshold"),
        CheckConstraint(
            "consecutive_failure_count >= 0",
            name="consecutive_failure_count",
        ),
        CheckConstraint(
            "timeout_seconds <= interval_seconds",
            name="timeout_not_exceed_interval",
        ),
        CheckConstraint(
            """
            (execution_lease_token IS NULL AND execution_lease_until IS NULL)
            OR
            (execution_lease_token IS NOT NULL AND execution_lease_until IS NOT NULL)
            """,
            name="execution_lease_pair",
        ),
        Index(
            "ix_health_check_configs_enabled_next_execution",
            "is_enabled",
            "next_execution_at",
        ),
    )
