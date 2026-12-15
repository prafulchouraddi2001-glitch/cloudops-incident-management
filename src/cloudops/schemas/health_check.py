from datetime import datetime
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)


class HealthCheckConfigCreate(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    endpoint_path: str = Field(min_length=1, max_length=2048)
    http_method: str = "GET"
    expected_status_code: int = Field(default=200, ge=100, le=599)
    interval_seconds: int = Field(gt=0)
    timeout_seconds: int = Field(gt=0)
    failure_threshold: int = Field(default=3, gt=0)

    @field_validator("name", "endpoint_path")
    @classmethod
    def strip_whitespace(cls, value: str) -> str:
        value = value.strip()

        if not value:
            raise ValueError("Field cannot be empty or whitespace")

        return value

    @field_validator("http_method")
    @classmethod
    def normalize_http_method(cls, value: str) -> str:
        value = value.strip().upper()

        if value not in {"GET", "HEAD"}:
            raise ValueError("HTTP method must be GET or HEAD")

        return value

    @model_validator(mode="after")
    def validate_timeout(self) -> "HealthCheckConfigCreate":
        if self.timeout_seconds > self.interval_seconds:
            raise ValueError("timeout_seconds cannot exceed interval_seconds")

        return self


class HealthCheckConfigUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=150)
    endpoint_path: str | None = Field(
        default=None,
        min_length=1,
        max_length=2048,
    )
    http_method: str | None = None
    expected_status_code: int | None = Field(default=None, ge=100, le=599)
    interval_seconds: int | None = Field(default=None, gt=0)
    timeout_seconds: int | None = Field(default=None, gt=0)
    failure_threshold: int | None = Field(default=None, gt=0)
    is_enabled: bool | None = None

    @field_validator("name", "endpoint_path")
    @classmethod
    def strip_whitespace(cls, value: str | None) -> str | None:
        if value is None:
            return value

        value = value.strip()

        if not value:
            raise ValueError("Field cannot be empty or whitespace")

        return value

    @field_validator("http_method")
    @classmethod
    def normalize_http_method(cls, value: str | None) -> str | None:
        if value is None:
            return value

        value = value.strip().upper()

        if value not in {"GET", "HEAD"}:
            raise ValueError("HTTP method must be GET or HEAD")

        return value

    @model_validator(mode="after")
    def validate_update(self) -> "HealthCheckConfigUpdate":
        if not self.model_fields_set:
            raise ValueError("At least one field must be provided")

        for field in self.model_fields_set:
            if getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")

        if (
            self.timeout_seconds is not None
            and self.interval_seconds is not None
            and self.timeout_seconds > self.interval_seconds
        ):
            raise ValueError("timeout_seconds cannot exceed interval_seconds")

        return self


class HealthCheckConfigResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    service_id: UUID
    name: str
    endpoint_path: str
    http_method: str
    expected_status_code: int
    interval_seconds: int
    timeout_seconds: int
    failure_threshold: int
    consecutive_failure_count: int
    is_enabled: bool
    created_at: datetime
    updated_at: datetime


class HealthCheckResultResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    config_id: UUID | None
    service_id: UUID
    status: str
    response_time_ms: int | None
    http_status_code: int | None
    error_message: str | None
    checked_at: datetime


class HealthCheckSummaryResponse(BaseModel):
    service_id: UUID
    latest_status: str | None
    total_checks: int
    successful_checks: int
    failed_checks: int
    timed_out_checks: int
    success_rate_percent: float
    average_response_time_ms: float | None
    last_checked_at: datetime | None
