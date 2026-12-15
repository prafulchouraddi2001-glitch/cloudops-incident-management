import json
import logging
from types import SimpleNamespace

from cloudops.core.logging import JSONFormatter
from cloudops.workers.observability import log_task_failure


def test_task_failure_is_logged_with_structured_context(
    caplog,
) -> None:
    exception = RuntimeError("Unexpected worker failure")
    sender = SimpleNamespace(name="cloudops.health_checks.execute")

    with caplog.at_level(logging.ERROR, logger="cloudops.workers.observability"):
        log_task_failure(
            sender=sender,
            task_id="task-123",
            exception=exception,
        )

    record = caplog.records[-1]

    assert record.message == "Background task failed"
    assert record.event == "background_task_failed"
    assert record.task_name == "cloudops.health_checks.execute"
    assert record.task_id == "task-123"
    assert record.exception_type == "RuntimeError"
    assert record.error_message == "Unexpected worker failure"
    assert record.timestamp


def test_task_failure_handles_missing_exception(caplog) -> None:
    sender = SimpleNamespace(name="cloudops.alerts.process")

    with caplog.at_level(logging.ERROR, logger="cloudops.workers.observability"):
        log_task_failure(
            sender=sender,
            task_id="task-456",
        )

    record = caplog.records[-1]

    assert record.exception_type == "Unknown"
    assert record.error_message == "Unknown task failure"
    assert record.task_name == "cloudops.alerts.process"




def test_task_failure_log_redacts_sensitive_values() -> None:
    record = logging.LogRecord(
        name="cloudops.workers.observability",
        level=logging.ERROR,
        pathname=__file__,
        lineno=1,
        msg="Background task failed",
        args=(),
        exc_info=None,
    )

    record.task_name = "cloudops.notifications.process"
    record.task_id = "task-789"
    record.error_message = "password=supersecret123"
    record.exception_type = "RuntimeError"

    output = JSONFormatter().format(record)
    log_data = json.loads(output)

    assert log_data["error_message"] == "password=[REDACTED]"
    assert "supersecret123" not in output