import uuid
from datetime import UTC, datetime
from typing import Any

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
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from cloudops.models.base import Base, UUIDPrimaryKeyMixin


class IncidentEvent(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "incident_events"

    incident_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("incidents.id", ondelete="RESTRICT"),
        nullable=False,
    )

    actor_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    event_type: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
    )

    previous_status: Mapped[str | None] = mapped_column(
        String(30),
        nullable=True,
    )

    new_status: Mapped[str | None] = mapped_column(
        String(30),
        nullable=True,
    )

    description: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    metadata_: Mapped[dict[str, Any]] = mapped_column(
        "metadata",
        JSONB,
        nullable=False,
        default=dict,
        server_default=text("'{}'::jsonb"),
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
        server_default=text("now()"),
    )

    __table_args__ = (
        UniqueConstraint(
            "id",
            "incident_id",
            name="uq_incident_events_id_incident_id",
        ),
        Index(
            "ix_incident_events_incident_created",
            "incident_id",
            "created_at",
            "id",
        ),
        CheckConstraint(
            """
            (
                previous_status IS NULL
                AND new_status IS NULL
            )
            OR (
                previous_status = 'OPEN'
                AND new_status = 'ACKNOWLEDGED'
            )
            OR (
                previous_status = 'OPEN'
                AND new_status = 'RESOLVED'
            )
            OR (
                previous_status = 'ACKNOWLEDGED'
                AND new_status = 'INVESTIGATING'
            )
            OR (
                previous_status = 'ACKNOWLEDGED'
                AND new_status = 'RESOLVED'
            )
            OR (
                previous_status = 'INVESTIGATING'
                AND new_status = 'RESOLVED'
            )
            OR (
                previous_status = 'RESOLVED'
                AND new_status = 'CLOSED'
            )
            """,
            name="status_transition",
        ),
        CheckConstraint(
            """
            (previous_status IS NULL OR previous_status IN (
                'OPEN', 'ACKNOWLEDGED', 'INVESTIGATING', 'RESOLVED', 'CLOSED'
            ))
            AND
            (new_status IS NULL OR new_status IN (
                'OPEN', 'ACKNOWLEDGED', 'INVESTIGATING', 'RESOLVED', 'CLOSED'
            ))
            """,
            name="status_values",
        ),
        CheckConstraint(
            "jsonb_typeof(metadata) = 'object'",
            name="metadata_object",
        ),
    )
