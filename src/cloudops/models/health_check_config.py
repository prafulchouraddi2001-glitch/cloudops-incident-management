import uuid

from sqlalchemy import (
    Boolean,
    CheckConstraint,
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
        Index(
            "ix_health_check_configs_enabled_next_execution",
            "is_enabled",
            "service_id",
        ),
    )
