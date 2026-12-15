from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class AlertIntegrationCreate(BaseModel):
    service_id: UUID
    name: str = Field(min_length=1, max_length=150)
    source: str = Field(min_length=1, max_length=100)

    @field_validator("name", "source")
    @classmethod
    def strip_whitespace(cls, value: str) -> str:
        value = value.strip()

        if not value:
            raise ValueError("Field cannot be empty or whitespace")

        return value


class AlertIntegrationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    service_id: UUID
    name: str
    source: str
    is_active: bool
    created_by: UUID | None
    last_used_at: datetime | None
    revoked_at: datetime | None
    created_at: datetime
    updated_at: datetime


class AlertIntegrationCredentialResponse(BaseModel):
    integration: AlertIntegrationResponse
    credential: str
