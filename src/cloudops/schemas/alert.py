from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class AlertResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    service_id: UUID
    integration_id: UUID | None
    incident_id: UUID | None
    health_check_config_id: UUID | None
    health_check_result_id: UUID | None
    resolved_at: datetime | None
    source_type: str
    external_event_id: str | None
    severity: str
    title: str
    payload: dict[str, Any]
    processing_status: str
    retry_count: int
    next_retry_at: datetime | None
    last_error: str | None
    received_at: datetime
    processed_at: datetime | None
