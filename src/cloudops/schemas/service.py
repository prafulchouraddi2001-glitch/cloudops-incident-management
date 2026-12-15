from datetime import datetime
from uuid import UUID

from pydantic import AnyHttpUrl, BaseModel, ConfigDict, Field, field_validator, model_validator


class ServiceCreate(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    slug: str = Field(min_length=1, max_length=150)
    description: str | None = Field(default=None, max_length=2000)
    base_url: AnyHttpUrl

    @field_validator("name", "slug")
    @classmethod
    def strip_whitespace(cls, value: str) -> str:
        value = value.strip()

        if not value:
            raise ValueError("Field cannot be empty or whitespace")

        return value


class ServiceUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=150)
    slug: str | None = Field(default=None, min_length=1, max_length=150)
    description: str | None = Field(default=None, max_length=2000)
    base_url: AnyHttpUrl | None = None

    @field_validator("name", "slug")
    @classmethod
    def strip_whitespace(cls, value: str | None) -> str | None:
        if value is None:
            return value

        value = value.strip()

        if not value:
            raise ValueError("Field cannot be empty or whitespace")

        return value

    @model_validator(mode="after")
    def validate_update(self) -> "ServiceUpdate":
        if not self.model_fields_set:
            raise ValueError("At least one field must be provided")

        for field in ("name", "slug", "base_url"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")

        return self


class ServiceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    slug: str
    description: str | None
    base_url: str
    owner_id: UUID
    is_active: bool
    created_at: datetime
    updated_at: datetime


class ServiceOperatorAssignmentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    service_id: UUID
    operator_id: UUID
    assigned_by: UUID | None
    created_at: datetime
