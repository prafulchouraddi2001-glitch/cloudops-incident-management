
from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class IncidentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    service_id: UUID
    assigned_to: UUID | None
    correlation_key: str | None
    title: str
    description: str | None
    severity: str
    status: str
    opened_at: datetime
    acknowledged_at: datetime | None
    resolved_at: datetime | None
    closed_at: datetime | None
    created_at: datetime
    updated_at: datetime


class IncidentEventResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    incident_id: UUID
    actor_id: UUID | None
    event_type: str
    previous_status: str | None
    new_status: str | None
    description: str | None
    metadata: dict[str, Any] = Field(validation_alias="metadata_")
    created_at: datetime


class IncidentActionRequest(BaseModel):
    description: str | None = Field(default=None, max_length=2000)


class IncidentAssignmentRequest(BaseModel):
    assignee_id: UUID
