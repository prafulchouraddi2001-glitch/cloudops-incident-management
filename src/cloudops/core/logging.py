
import json
import logging
import logging.config
import re
from datetime import UTC, datetime
from typing import Any

_STANDARD_RECORD_FIELDS = {
    "args",
    "asctime",
    "created",
    "exc_info",
    "exc_text",
    "filename",
    "funcName",
    "levelname",
    "levelno",
    "lineno",
    "message",
    "module",
    "msecs",
    "msg",
    "name",
    "pathname",
    "process",
    "processName",
    "relativeCreated",
    "stack_info",
    "thread",
    "threadName",
    "taskName",
}

_SENSITIVE_FIELD_PARTS = (
    "password",
    "passwd",
    "pwd",
    "secret",
    "token",
    "authorization",
    "api_key",
    "apikey",
    "credential",
)

_SENSITIVE_VALUE_PATTERN = re.compile(
    r"(?i)\b(password|passwd|pwd|secret|access[_-]?token|"
    r"refresh[_-]?token|api[_-]?key|authorization)\b"
    r"(\s*[:=]\s*)([^\s,;]+)"
)

_BEARER_PATTERN = re.compile(
    r"(?i)\b(Bearer|Basic)\s+[A-Za-z0-9._~+/=-]+"
)

_URL_CREDENTIAL_PATTERN = re.compile(
    r"(?i)\b([a-z][a-z0-9+.-]*://)"
    r"([^/@\s:]+):([^/@\s]+)@"
)


def _redact_text(value: str) -> str:
    """Redact common credentials embedded in log text."""
    value = _SENSITIVE_VALUE_PATTERN.sub(
        r"\1\2[REDACTED]",
        value,
    )
    value = _BEARER_PATTERN.sub(
        r"\1 [REDACTED]",
        value,
    )
    return _URL_CREDENTIAL_PATTERN.sub(
        r"\1\2:[REDACTED]@",
        value,
    )


def _sanitize_value(value: Any) -> Any:
    """Recursively sanitize structured log values."""
    if isinstance(value, dict):
        sanitized = {}
        for key, item in value.items():
            key_string = str(key)
            normalized_key = key_string.lower().replace("-", "_")

            if any(
                part in normalized_key
                for part in _SENSITIVE_FIELD_PARTS
            ):
                sanitized[key] = "[REDACTED]"
            else:
                sanitized[key] = _sanitize_value(item)
        return sanitized

    if isinstance(value, (list, tuple)):
        return [_sanitize_value(item) for item in value]

    if isinstance(value, str):
        return _redact_text(value)

    return value


class JSONFormatter(logging.Formatter):
    """Format log records as structured JSON with credential redaction."""

    def format(self, record: logging.LogRecord) -> str:
        log_entry = {
            "timestamp": datetime.fromtimestamp(
                record.created,
                tz=UTC,
            ).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": _redact_text(record.getMessage()),
        }

        if record.exc_info:
            log_entry["exception"] = _redact_text(
                self.formatException(record.exc_info)
            )

        if record.stack_info:
            log_entry["stack"] = _redact_text(
                self.formatStack(record.stack_info)
            )

        for key, value in record.__dict__.items():
            if key not in _STANDARD_RECORD_FIELDS and not key.startswith("_"):
                if any(
                    part in key.lower()
                    for part in _SENSITIVE_FIELD_PARTS
                ):
                    log_entry[key] = "[REDACTED]"
                else:
                    log_entry[key] = _sanitize_value(value)

        return json.dumps(log_entry, default=str)


def configure_logging(log_level: str = "INFO") -> None:
    """Configure consistent JSON logging for API and worker processes."""
    normalized_level = log_level.upper()

    if normalized_level not in logging.getLevelNamesMapping():
        raise ValueError(f"Invalid logging level: {log_level}")

    logging.config.dictConfig(
        {
            "version": 1,
            "disable_existing_loggers": False,
            "formatters": {
                "json": {
                    "()": JSONFormatter,
                },
            },
            "handlers": {
                "console": {
                    "class": "logging.StreamHandler",
                    "formatter": "json",
                    "stream": "ext://sys.stdout",
                },
            },
            "root": {
                "level": normalized_level,
                "handlers": ["console"],
            },
        }
    )
