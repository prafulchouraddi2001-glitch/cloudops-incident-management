import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    String,
    UniqueConstraint,
    true,
)
from sqlalchemy.orm import Mapped, mapped_column

from cloudops.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class AlertIntegration(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "alert_integrations"

    service_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("services.id", ondelete="RESTRICT"),
        nullable=False,
    )

    name: Mapped[str] = mapped_column(
        String(150),
        nullable=False,
    )

    source: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    credential_hash: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        unique=True,
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=true(),
    )

    created_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    last_used_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    revoked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    __table_args__ = (
        UniqueConstraint(
            "service_id",
            "name",
            name="uq_alert_integrations_service_id_name",
        ),
        UniqueConstraint(
            "id",
            "service_id",
            name="uq_alert_integrations_id_service_id",
        ),
        CheckConstraint(
            "revoked_at IS NULL OR is_active = FALSE",
            name="revoked_inactive",
        ),
    )