import uuid
from datetime import datetime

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

from cloudops.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class NotificationDelivery(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "notification_deliveries"

    incident_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("incidents.id", ondelete="RESTRICT"),
        nullable=False,
    )

    incident_event_id: Mapped[uuid.UUID] = mapped_column(
        nullable=False,
    )

    channel: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
    )

    recipient: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    delivery_status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="PENDING",
        server_default=text("'PENDING'"),
    )

    attempt_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=text("0"),
    )

    next_attempt_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    locked_until: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    lock_token: Mapped[uuid.UUID | None] = mapped_column(
        nullable=True,
    )

    last_attempt_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    delivered_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    last_error: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    __table_args__ = (
        ForeignKeyConstraint(
            ["incident_event_id", "incident_id"],
            ["incident_events.id", "incident_events.incident_id"],
            name="fk_notification_deliveries_event_incident",
            ondelete="RESTRICT",
        ),
        UniqueConstraint(
            "incident_event_id",
            "channel",
            "recipient",
            name="uq_notification_deliveries_event_channel_recipient",
        ),
        CheckConstraint(
            "delivery_status IN "
            "('PENDING', 'PROCESSING', 'DELIVERED', 'FAILED', 'CANCELLED')",
            name="delivery_status",
        ),
        CheckConstraint(
            "attempt_count >= 0",
            name="attempt_count",
        ),
        CheckConstraint(
            """
            (delivery_status = 'DELIVERED' AND delivered_at IS NOT NULL)
            OR
            (delivery_status != 'DELIVERED' AND delivered_at IS NULL)
            """,
            name="delivered_at_consistency",
        ),
        Index(
            "ix_notification_deliveries_status_next_attempt",
            "delivery_status",
            "next_attempt_at",
        ),
        Index(
            "ix_notification_deliveries_processing_lease",
            "locked_until",
            postgresql_where=text(
                "delivery_status = 'PROCESSING'"
            ),
        ),
    )