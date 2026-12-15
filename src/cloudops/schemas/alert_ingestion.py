from typing import Any

from pydantic import BaseModel, Field, field_validator


class AlertIngestionRequest(BaseModel):
    source: str = Field(min_length=1, max_length=100)
    external_event_id: str | None = Field(default=None, max_length=255)
    severity: str
    title: str = Field(min_length=1, max_length=200)
    payload: dict[str, Any]

    @field_validator("source", "title")
    @classmethod
    def strip_required_strings(cls, value: str) -> str:
        value = value.strip()

        if not value:
            raise ValueError("Field cannot be empty or whitespace.")

        return value

    @field_validator("external_event_id")
    @classmethod
    def strip_external_event_id(
        cls,
        value: str | None,
    ) -> str | None:
        if value is None:
            return None

        value = value.strip()

        if not value:
            raise ValueError("External event ID cannot be empty.")

        return value

    @field_validator("severity")
    @classmethod
    def validate_severity(cls, value: str) -> str:
        value = value.strip().upper()

        if value not in {"LOW", "MEDIUM", "HIGH", "CRITICAL"}:
            raise ValueError("Invalid alert severity.")

        return value
