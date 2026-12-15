from typing import Any

from sqlalchemy.orm import Session

from cloudops.core.rate_limit import check_rate_limit
from cloudops.models.alert import Alert
from cloudops.repositories.alert import create_external_alert
from cloudops.repositories.audit import create_audit_log
from cloudops.schemas.alert_ingestion import AlertIngestionRequest
from cloudops.services.alert_integration import authenticate_integration


class AlertSourceMismatchError(Exception):
    """Raised when an alert source does not match its integration."""


class AlertIdempotencyError(Exception):
    """Raised when an alert has an invalid idempotency identifier."""


class AlertRateLimitExceededError(Exception):
    """Raised when an integration exceeds its ingestion rate limit."""

    def __init__(self, retry_after_seconds: int):
        self.retry_after_seconds = retry_after_seconds
        super().__init__("Alert ingestion rate limit exceeded.")


SENSITIVE_PAYLOAD_KEYS = {
    "password",
    "passwd",
    "secret",
    "client_secret",
    "secret_key",
    "token",
    "access_token",
    "refresh_token",
    "api_key",
    "apikey",
    "access_key",
    "private_key",
    "authorization",
    "credential",
    "credentials",
    "cookie",
    "set_cookie",
}


def redact_sensitive_payload(payload: Any) -> Any:
    if isinstance(payload, dict):
        redacted = {}

        for key, value in payload.items():
            normalized_key = str(key).casefold().replace("-", "_")

            is_sensitive = (
                normalized_key in SENSITIVE_PAYLOAD_KEYS
                or any(
                    normalized_key.endswith(f"_{sensitive_key}")
                    for sensitive_key in SENSITIVE_PAYLOAD_KEYS
                )
            )

            redacted[key] = (
                "[REDACTED]"
                if is_sensitive
                else redact_sensitive_payload(value)
            )

        return redacted

    if isinstance(payload, list):
        return [
            redact_sensitive_payload(item)
            for item in payload
        ]

    return payload


def ingest_external_alert(
    db: Session,
    credential: str,
    request: AlertIngestionRequest,
    idempotency_key: str | None = None,
) -> tuple[Alert, bool]:
    integration = authenticate_integration(
        db=db,
        credential=credential,
    )

    if integration.source.casefold() != request.source.casefold():
        raise AlertSourceMismatchError(
            "Alert source does not match the integration source."
        )

    body_event_id = request.external_event_id

    if idempotency_key is not None:
        idempotency_key = idempotency_key.strip()

        if not idempotency_key or len(idempotency_key) > 255:
            raise AlertIdempotencyError(
                "Invalid Idempotency-Key header."
            )

    if (
        body_event_id is not None
        and idempotency_key is not None
        and body_event_id != idempotency_key
    ):
        raise AlertIdempotencyError(
            "Idempotency-Key conflicts with external_event_id."
        )

    external_event_id = body_event_id or idempotency_key

    if external_event_id is None:
        raise AlertIdempotencyError(
            "An external_event_id or Idempotency-Key is required."
        )

    allowed, retry_after = check_rate_limit(integration.id)

    if not allowed:
        raise AlertRateLimitExceededError(retry_after)

    safe_payload = redact_sensitive_payload(request.payload)

    alert, created = create_external_alert(
        db=db,
        integration_id=integration.id,
        service_id=integration.service_id,
        external_event_id=external_event_id,
        severity=request.severity,
        title=request.title,
        payload=safe_payload,
    )

    if created:
        create_audit_log(
            db=db,
            actor_id=None,
            action="ALERT_INGESTED",
            resource_type="ALERT",
            resource_id=alert.id,
            metadata={
                "integration_id": str(integration.id),
                "service_id": str(integration.service_id),
                "external_event_id": alert.external_event_id,
                "severity": alert.severity,
                "source_type": alert.source_type,
            },
        )

    return alert, created
