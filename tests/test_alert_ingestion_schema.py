import pytest
from pydantic import ValidationError

from cloudops.schemas.alert_ingestion import AlertIngestionRequest


def test_alert_ingestion_request_accepts_valid_data():
    request = AlertIngestionRequest(
        source="prometheus",
        external_event_id="event-123",
        severity="high",
        title="CPU usage high",
        payload={"cpu_usage": 95},
    )

    assert request.source == "prometheus"
    assert request.external_event_id == "event-123"
    assert request.severity == "HIGH"
    assert request.title == "CPU usage high"


def test_alert_ingestion_request_accepts_missing_external_event_id():
    request = AlertIngestionRequest(
        source="prometheus",
        severity="HIGH",
        title="CPU usage high",
        payload={"cpu_usage": 95},
    )

    assert request.external_event_id is None


@pytest.mark.parametrize(
    "severity",
    ["", "INVALID", "INFO", "WARNING"],
)
def test_alert_ingestion_request_rejects_invalid_severity(severity):
    with pytest.raises(ValidationError):
        AlertIngestionRequest(
            source="prometheus",
            severity=severity,
            title="CPU usage high",
            payload={},
        )


@pytest.mark.parametrize("field", ["source", "title"])
def test_alert_ingestion_request_rejects_whitespace(field):
    data = {
        "source": "prometheus",
        "severity": "HIGH",
        "title": "CPU usage high",
        "payload": {},
    }
    data[field] = "   "

    with pytest.raises(ValidationError):
        AlertIngestionRequest(**data)


def test_alert_ingestion_request_rejects_empty_external_event_id():
    with pytest.raises(ValidationError):
        AlertIngestionRequest(
            source="prometheus",
            external_event_id="   ",
            severity="HIGH",
            title="CPU usage high",
            payload={},
        )


def test_alert_ingestion_request_rejects_invalid_payload_type():
    with pytest.raises(ValidationError):
        AlertIngestionRequest(
            source="prometheus",
            severity="HIGH",
            title="CPU usage high",
            payload=["invalid"],
        )
