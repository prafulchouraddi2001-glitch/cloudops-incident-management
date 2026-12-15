
import logging
import smtplib
from datetime import UTC, datetime
from email.message import EmailMessage
from uuid import UUID

from sqlalchemy import and_, select

from cloudops.core.config import get_settings
from cloudops.core.database import get_session_factory
from cloudops.models.incident import Incident
from cloudops.models.incident_event import IncidentEvent
from cloudops.models.notification_delivery import NotificationDelivery
from cloudops.models.service import Service
from cloudops.repositories.notification import (
    claim_notification_execution,
    mark_notification_delivery_delivered,
    mark_notification_delivery_failed,
)
from cloudops.workers.celery_app import celery_app
from cloudops.workers.observability import log_task_outcome_failure

logger = logging.getLogger(__name__)


class PermanentNotificationError(Exception):
    pass


def _get_notification_context(
    db,
    notification_id: UUID,
    lock_token: UUID,
):
    statement = (
        select(
            NotificationDelivery,
            IncidentEvent,
            Incident,
            Service,
        )
        .join(
            IncidentEvent,
            and_(
                IncidentEvent.id
                == NotificationDelivery.incident_event_id,
                IncidentEvent.incident_id
                == NotificationDelivery.incident_id,
            ),
        )
        .join(
            Incident,
            Incident.id == NotificationDelivery.incident_id,
        )
        .join(
            Service,
            Service.id == Incident.service_id,
        )
        .where(
            NotificationDelivery.id == notification_id,
            NotificationDelivery.delivery_status == "PROCESSING",
            NotificationDelivery.lock_token == lock_token,
            NotificationDelivery.locked_until > datetime.now(UTC),
        )
    )

    return db.execute(statement).one_or_none()


def _build_notification_email(
    delivery: NotificationDelivery,
    event: IncidentEvent,
    incident: Incident,
    service: Service,
    sender_email: str,
) -> EmailMessage:
    message = EmailMessage()

    message["Subject"] = (
        f"[CloudOps][{incident.severity}] "
        f"{incident.title} - {event.event_type}"
    )
    message["From"] = sender_email
    message["To"] = delivery.recipient

    status_transition = (
        f"{event.previous_status} -> {event.new_status}"
        if event.previous_status and event.new_status
        else "Not applicable"
    )

    body = f"""CloudOps Incident Notification

Service: {service.name}
Incident: {incident.title}
Incident ID: {incident.id}
Severity: {incident.severity}
Current status: {incident.status}

Event: {event.event_type}
Status transition: {status_transition}
Event time: {event.created_at.isoformat()}

Incident description:
{incident.description or "No description provided."}

Event description:
{event.description or "No additional event details."}

This is an automated notification from CloudOps.
"""

    message.set_content(body)

    return message


def _send_notification_email(
    delivery: NotificationDelivery,
    event: IncidentEvent,
    incident: Incident,
    service: Service,
) -> str | None:
    settings = get_settings()

    if delivery.channel != "EMAIL":
        raise PermanentNotificationError(
            "Unsupported notification channel."
        )

    if bool(settings.smtp_username) != bool(settings.smtp_password):
        raise PermanentNotificationError(
            "SMTP authentication configuration is incomplete."
        )

    message = _build_notification_email(
        delivery=delivery,
        event=event,
        incident=incident,
        service=service,
        sender_email=settings.smtp_sender_email,
    )

    with smtplib.SMTP(
        settings.smtp_host,
        settings.smtp_port,
        timeout=settings.smtp_timeout_seconds,
    ) as smtp:
        smtp.ehlo()

        if settings.smtp_use_tls:
            smtp.starttls()
            smtp.ehlo()

        if settings.smtp_username:
            smtp.login(
                settings.smtp_username,
                settings.smtp_password,
            )

        refused_recipients = smtp.send_message(message)

        if refused_recipients:
            raise smtplib.SMTPRecipientsRefused(
                refused_recipients
            )

    return "SMTP_ACCEPTED"


def _get_safe_failure_details(
    exc: Exception,
) -> tuple[str, bool]:
    if isinstance(exc, PermanentNotificationError):
        return str(exc), True

    if isinstance(exc, smtplib.SMTPAuthenticationError):
        return (
            f"SMTP authentication failed "
            f"(response code {exc.smtp_code}).",
            True,
        )

    if isinstance(exc, smtplib.SMTPRecipientsRefused):
        return "SMTP server rejected the recipient.", True

    if isinstance(exc, smtplib.SMTPResponseException):
        permanent = exc.smtp_code >= 500

        return (
            f"SMTP server rejected the message "
            f"(response code {exc.smtp_code}).",
            permanent,
        )

    if isinstance(exc, smtplib.SMTPServerDisconnected):
        return "SMTP server disconnected.", False

    if isinstance(exc, (TimeoutError, OSError)):
        return "SMTP connection failed or timed out.", False

    return (
        f"Unexpected notification processing error "
        f"({type(exc).__name__}).",
        False,
    )


@celery_app.task(name="cloudops.notifications.process")
def process_notification_task(
    notification_id: str,
    lock_token: str,
) -> dict:
    try:
        parsed_notification_id = UUID(notification_id)
        parsed_lock_token = UUID(lock_token)
    except ValueError:
        return {
            "execution": "INVALID",
            "notification_id": notification_id,
            "reason": "Invalid notification or lock UUID.",
        }

    db = get_session_factory()()

    try:
        execution_token = claim_notification_execution(
            db=db,
            notification_id=parsed_notification_id,
            lock_token=parsed_lock_token,
        )

        if execution_token is None:
            db.rollback()

            return {
                "execution": "SKIPPED",
                "notification_id": notification_id,
                "reason": "Notification execution is already claimed or lease is no longer valid.",
            }

        context = _get_notification_context(
            db=db,
            notification_id=parsed_notification_id,
            lock_token=execution_token,
        )

        if context is None:
            db.rollback()

            return {
                "execution": "SKIPPED",
                "notification_id": notification_id,
                "reason": "Notification lease is no longer valid.",
            }

        delivery, event, incident, service = context

        attempt_count = delivery.attempt_count
        settings = get_settings()

        # Release the read transaction before contacting SMTP.
        db.commit()

        try:
            response_code = _send_notification_email(
                delivery=delivery,
                event=event,
                incident=incident,
                service=service,
            )

        except Exception as exc:
            safe_error, permanent = _get_safe_failure_details(exc)

            db.rollback()

            updated = mark_notification_delivery_failed(
                db=db,
                notification_id=parsed_notification_id,
                lock_token=execution_token,
                error_message=safe_error,
                max_attempts=settings.notification_max_attempts,
                retry_delay_seconds=(
                    settings.notification_retry_delay_seconds
                ),
                permanent=permanent,
            )

            if not updated:
                db.rollback()

                return {
                    "execution": "SKIPPED",
                    "notification_id": notification_id,
                    "reason": "Notification lease is no longer owned.",
                }

            db.commit()

            execution = (
                "FAILED"
                if permanent
                or attempt_count >= settings.notification_max_attempts
                else "RETRY_SCHEDULED"
            )

            if execution == "FAILED":
                log_task_outcome_failure(
                    task_name="cloudops.notifications.process",
                    entity_id=notification_id,
                    attempt_count=attempt_count,
                )

            logger.warning(
                "Notification %s outcome: %s; error=%s",
                notification_id,
                execution,
                safe_error,
            )

            return {
                "execution": execution,
                "notification_id": notification_id,
                "attempt_count": attempt_count,
                "reason": safe_error,
            }

        updated = mark_notification_delivery_delivered(
            db=db,
            notification_id=parsed_notification_id,
            lock_token=execution_token,
            response_code=response_code,
        )

        if not updated:
            db.rollback()

            return {
                "execution": "SKIPPED",
                "notification_id": notification_id,
                "reason": "Notification lease is no longer owned.",
            }

        db.commit()

        return {
            "execution": "DELIVERED",
            "notification_id": notification_id,
            "attempt_count": attempt_count,
            "response_code": response_code,
        }

    except Exception:
        db.rollback()
        logger.exception(
            "Unexpected notification worker failure: %s",
            notification_id,
        )
        raise

    finally:
        db.close()
