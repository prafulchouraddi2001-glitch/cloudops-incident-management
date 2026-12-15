import json
import logging

import pytest

from cloudops.core.logging import (
    JSONFormatter,
    configure_logging,
)


def test_json_formatter_includes_standard_fields():
    record = logging.LogRecord(
        name="cloudops.test",
        level=logging.INFO,
        pathname=__file__,
        lineno=10,
        msg="Health check completed",
        args=(),
        exc_info=None,
    )

    formatted = JSONFormatter().format(record)
    payload = json.loads(formatted)

    assert payload["level"] == "INFO"
    assert payload["logger"] == "cloudops.test"
    assert payload["message"] == "Health check completed"
    assert "timestamp" in payload


def test_json_formatter_includes_extra_fields():
    record = logging.LogRecord(
        name="cloudops.test",
        level=logging.WARNING,
        pathname=__file__,
        lineno=20,
        msg="Task failed",
        args=(),
        exc_info=None,
    )
    record.task_id = "task-123"

    payload = json.loads(JSONFormatter().format(record))

    assert payload["task_id"] == "task-123"


def test_json_formatter_includes_exception_details():
    try:
        raise ValueError("Example failure")
    except ValueError:
        import sys

        exc_info = sys.exc_info()

    record = logging.LogRecord(
        name="cloudops.test",
        level=logging.ERROR,
        pathname=__file__,
        lineno=30,
        msg="Operation failed",
        args=(),
        exc_info=exc_info,
    )

    payload = json.loads(JSONFormatter().format(record))

    assert "exception" in payload
    assert "ValueError: Example failure" in payload["exception"]


def test_configure_logging_sets_root_level():
    configure_logging("DEBUG")

    assert logging.getLogger().level == logging.DEBUG


def test_configure_logging_rejects_invalid_level():
    with pytest.raises(ValueError, match="Invalid logging level"):
        configure_logging("INVALID")


def test_json_formatter_redacts_sensitive_extra_fields():
    record = logging.LogRecord(
        name="cloudops.test",
        level=logging.INFO,
        pathname=__file__,
        lineno=40,
        msg="Request completed with password=visible123",
        args=(),
        exc_info=None,
    )
    record.password = "secret-value"
    record.password_hash = "$argon2id$test-password-hash"
    record.metadata = {
        "api_key": "nested-secret",
        "password_hash": "nested-password-hash",
        "task_id": "task-456",
    }

    formatted = JSONFormatter().format(record)
    payload = json.loads(formatted)

    assert "visible123" not in formatted
    assert "secret-value" not in formatted
    assert "$argon2id$test-password-hash" not in formatted
    assert "nested-secret" not in formatted
    assert "nested-password-hash" not in formatted
    assert payload["password"] == "[REDACTED]"
    assert payload["password_hash"] == "[REDACTED]"
    assert payload["metadata"]["api_key"] == "[REDACTED]"
    assert payload["metadata"]["password_hash"] == "[REDACTED]"
    assert payload["metadata"]["task_id"] == "task-456"


def test_json_formatter_redacts_credentials_from_exception():
    try:
        raise ValueError(
            "Request failed: https://user:password123@example.com with Bearer abc.def.ghi"
        )
    except ValueError:
        import sys

        exc_info = sys.exc_info()

    record = logging.LogRecord(
        name="cloudops.test",
        level=logging.ERROR,
        pathname=__file__,
        lineno=60,
        msg="Operation failed",
        args=(),
        exc_info=exc_info,
    )

    formatted = JSONFormatter().format(record)
    payload = json.loads(formatted)

    assert "password123" not in formatted
    assert "abc.def.ghi" not in formatted
    assert "[REDACTED]@" in payload["exception"]
    assert "Bearer [REDACTED]" in payload["exception"]


def test_json_formatter_redacts_database_url_credentials():
    record = logging.LogRecord(
        name="cloudops.test",
        level=logging.ERROR,
        pathname=__file__,
        lineno=80,
        msg=(
            "Database connection failed: "
            "postgresql+psycopg://cloudops:db-secret"
            "@db.internal:5432/cloudops"
        ),
        args=(),
        exc_info=None,
    )

    formatted = JSONFormatter().format(record)

    assert "db-secret" not in formatted
    assert "[REDACTED]@" in formatted
    assert "postgresql+psycopg://" in formatted


def test_json_formatter_redacts_hyphenated_and_compound_secret_fields():
    record = logging.LogRecord(
        name="cloudops.test",
        level=logging.ERROR,
        pathname=__file__,
        lineno=100,
        msg="External integration failed",
        args=(),
        exc_info=None,
    )
    record.api_key = "api-secret"
    record.client_secret = "client-secret"
    record.metadata = {
        "api-key": "hyphenated-api-secret",
        "smtp-password": "smtp-secret",
        "task_id": "task-789",
    }

    formatted = JSONFormatter().format(record)
    payload = json.loads(formatted)

    assert "api-secret" not in formatted
    assert "client-secret" not in formatted
    assert "hyphenated-api-secret" not in formatted
    assert "smtp-secret" not in formatted

    assert payload["api_key"] == "[REDACTED]"
    assert payload["client_secret"] == "[REDACTED]"
    assert payload["metadata"]["api-key"] == "[REDACTED]"
    assert payload["metadata"]["smtp-password"] == "[REDACTED]"
    assert payload["metadata"]["task_id"] == "task-789"


def test_configure_logging_emits_structured_json_to_stdout(capsys):
    configure_logging("INFO")

    logger = logging.getLogger("cloudops.integration")

    logger.info(
        "Request processed",
        extra={
            "request_id": "request-123",
            "service": "cloudops-api",
            "password": "sensitive-value",
        },
    )

    output = capsys.readouterr().out.strip()
    payload = json.loads(output)

    assert payload["level"] == "INFO"
    assert payload["logger"] == "cloudops.integration"
    assert payload["message"] == "Request processed"
    assert payload["request_id"] == "request-123"
    assert payload["service"] == "cloudops-api"
    assert payload["password"] == "[REDACTED]"
    assert "sensitive-value" not in output
