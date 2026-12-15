from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy import func, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from cloudops.models.notification_attempt import NotificationAttempt
from cloudops.models.notification_delivery import NotificationDelivery
from cloudops.models.service import Service
from cloudops.models.service_operator_assignment import ServiceOperatorAssignment
from cloudops.models.user import User


def create_notification_delivery(
    db: Session,
    incident_id: UUID,
    incident_event_id: UUID,
    channel: str,
    recipient: str,
) -> NotificationDelivery | None:
    statement = (
        insert(NotificationDelivery)
        .values(
            incident_id=incident_id,
            incident_event_id=incident_event_id,
            channel=channel,
            recipient=recipient,
            delivery_status="PENDING",
            attempt_count=0,
        )
        .on_conflict_do_nothing(
            constraint="uq_notification_deliveries_event_channel_recipient",
        )
        .returning(NotificationDelivery)
    )

    return db.scalars(statement).one_or_none()


def get_notification_delivery(
    db: Session,
    notification_id: UUID,
) -> NotificationDelivery | None:
    statement = select(NotificationDelivery).where(
        NotificationDelivery.id == notification_id
    )

    return db.scalar(statement)


def get_notification_deliveries(
    db: Session,
    incident_id: UUID | None = None,
    recipient: str | None = None,
    limit: int = 100,
    offset: int = 0,
) -> list[NotificationDelivery]:
    statement = select(NotificationDelivery)

    if incident_id is not None:
        statement = statement.where(
            NotificationDelivery.incident_id == incident_id
        )

    if recipient is not None:
        statement = statement.where(
            NotificationDelivery.recipient == recipient
        )

    statement = (
        statement
        .order_by(
            NotificationDelivery.created_at.desc(),
            NotificationDelivery.id.desc(),
        )
        .limit(limit)
        .offset(offset)
    )

    return list(db.scalars(statement).all())


def get_notification_attempts(
    db: Session,
    notification_id: UUID,
) -> list[NotificationAttempt]:
    statement = (
        select(NotificationAttempt)
        .where(
            NotificationAttempt.notification_delivery_id == notification_id
        )
        .order_by(
            NotificationAttempt.attempt_number.asc(),
            NotificationAttempt.id.asc(),
        )
    )

    return list(db.scalars(statement).all())

def claim_notification_execution(
    db: Session,
    notification_id: UUID,
    lock_token: UUID,
) -> UUID | None:
    execution_token = uuid4()

    statement = (
        update(NotificationDelivery)
        .where(
            NotificationDelivery.id == notification_id,
            NotificationDelivery.delivery_status == "PROCESSING",
            NotificationDelivery.lock_token == lock_token,
            NotificationDelivery.locked_until > datetime.now(UTC),
        )
        .values(lock_token=execution_token)
        .returning(NotificationDelivery.lock_token)
    )

    return db.execute(statement).scalar_one_or_none()

def get_notification_recipients(
    db: Session,
    service_id: UUID,
) -> list[str]:
    owner_recipients = (
        select(func.lower(func.trim(User.email)).label("recipient"))
        .join(Service, Service.owner_id == User.id)
        .where(
            Service.id == service_id,
            User.is_active.is_(True),
        )
    )

    operator_recipients = (
        select(func.lower(func.trim(User.email)).label("recipient"))
        .join(
            ServiceOperatorAssignment,
            ServiceOperatorAssignment.operator_id == User.id,
        )
        .where(
            ServiceOperatorAssignment.service_id == service_id,
            User.is_active.is_(True),
        )
    )

    statement = (
        owner_recipients
        .union(operator_recipients)
        .order_by("recipient")
    )

    return list(db.scalars(statement).all())

def claim_pending_notification_deliveries(
    db: Session,
    batch_size: int = 100,
    lease_seconds: int = 60,
    max_attempts: int = 5,
) -> list[NotificationDelivery]:
    if batch_size <= 0:
        raise ValueError("batch_size must be greater than zero")

    if lease_seconds <= 0:
        raise ValueError("lease_seconds must be greater than zero")

    if max_attempts <= 0:
        raise ValueError("max_attempts must be greater than zero")

    now = datetime.now(UTC)
    lease_expiry = now + timedelta(seconds=lease_seconds)

    statement = (
        select(NotificationDelivery)
        .where(
            or_(
                (
                    (NotificationDelivery.delivery_status == "PENDING")
                    & (
                        NotificationDelivery.next_attempt_at.is_(None)
                        | (NotificationDelivery.next_attempt_at <= now)
                    )
                ),
                (
                    (NotificationDelivery.delivery_status == "PROCESSING")
                    & (
                        NotificationDelivery.locked_until.is_(None)
                        | (NotificationDelivery.locked_until <= now)
                    )
                ),
            )
        )
        .order_by(
            NotificationDelivery.created_at,
            NotificationDelivery.id,
        )
        .limit(batch_size)
        .with_for_update(skip_locked=True)
    )

    deliveries = list(db.scalars(statement).all())
    claimed_deliveries = []

    for delivery in deliveries:
        if delivery.delivery_status == "PROCESSING":
            previous_attempt_statement = (
                select(NotificationAttempt)
                .where(
                    NotificationAttempt.notification_delivery_id
                    == delivery.id,
                    NotificationAttempt.status == "PROCESSING",
                )
                .order_by(NotificationAttempt.attempt_number.desc())
                .limit(1)
                .with_for_update()
            )

            previous_attempt = db.scalar(previous_attempt_statement)

            if previous_attempt is not None:
                previous_attempt.status = "FAILED"
                previous_attempt.response_code = "LEASE_EXPIRED"
                previous_attempt.error_message = (
                    "Processing lease expired; delivery outcome is unknown."
                )

        if delivery.attempt_count >= max_attempts:
            delivery.delivery_status = "FAILED"
            delivery.locked_until = None
            delivery.lock_token = None
            delivery.next_attempt_at = None
            delivery.last_error = (
                "Maximum notification delivery attempts exhausted."
            )
            continue

        lock_token = uuid4()
        attempt_number = delivery.attempt_count + 1

        delivery.delivery_status = "PROCESSING"
        delivery.locked_until = lease_expiry
        delivery.lock_token = lock_token
        delivery.attempt_count = attempt_number
        delivery.last_attempt_at = now
        delivery.next_attempt_at = None
        delivery.last_error = None

        db.add(
            NotificationAttempt(
                notification_delivery_id=delivery.id,
                attempt_number=attempt_number,
                status="PROCESSING",
                attempted_at=now,
            )
        )

        claimed_deliveries.append(delivery)

    db.flush()

    return claimed_deliveries

def mark_notification_delivery_delivered(
    db: Session,
    notification_id: UUID,
    lock_token: UUID,
    response_code: str | None = None,
) -> bool:
    statement = (
        select(NotificationDelivery)
        .where(
            NotificationDelivery.id == notification_id,
            NotificationDelivery.delivery_status == "PROCESSING",
            NotificationDelivery.lock_token == lock_token,
            NotificationDelivery.locked_until > datetime.now(UTC),
        )
        .with_for_update()
    )

    delivery = db.scalar(statement)

    if delivery is None:
        return False

    attempt_statement = (
        select(NotificationAttempt)
        .where(
            NotificationAttempt.notification_delivery_id == delivery.id,
            NotificationAttempt.attempt_number == delivery.attempt_count,
            NotificationAttempt.status == "PROCESSING",
        )
        .with_for_update()
    )

    attempt = db.scalar(attempt_statement)

    if attempt is None:
        return False

    now = datetime.now(UTC)

    attempt.status = "DELIVERED"
    attempt.response_code = response_code
    attempt.error_message = None

    delivery.delivery_status = "DELIVERED"
    delivery.delivered_at = now
    delivery.locked_until = None
    delivery.lock_token = None
    delivery.next_attempt_at = None
    delivery.last_error = None

    db.flush()

    return True

def mark_notification_delivery_failed(
    db: Session,
    notification_id: UUID,
    lock_token: UUID,
    error_message: str,
    max_attempts: int = 5,
    retry_delay_seconds: int = 60,
    permanent: bool = False,
) -> bool:
    if max_attempts <= 0:
        raise ValueError("max_attempts must be greater than zero")

    if retry_delay_seconds < 0:
        raise ValueError("retry_delay_seconds cannot be negative")

    statement = (
        select(NotificationDelivery)
        .where(
            NotificationDelivery.id == notification_id,
            NotificationDelivery.delivery_status == "PROCESSING",
            NotificationDelivery.lock_token == lock_token,
            NotificationDelivery.locked_until > datetime.now(UTC),
        )
        .with_for_update()
    )

    delivery = db.scalar(statement)

    if delivery is None:
        return False

    attempt_statement = (
        select(NotificationAttempt)
        .where(
            NotificationAttempt.notification_delivery_id == delivery.id,
            NotificationAttempt.attempt_number == delivery.attempt_count,
            NotificationAttempt.status == "PROCESSING",
        )
        .with_for_update()
    )

    attempt = db.scalar(attempt_statement)

    if attempt is None:
        return False

    now = datetime.now(UTC)
    safe_error = error_message[:5000]

    attempt.status = "FAILED"
    attempt.response_code = (
        "PERMANENT_FAILURE" if permanent else "DELIVERY_FAILED"
    )
    attempt.error_message = safe_error

    delivery.last_error = safe_error
    delivery.locked_until = None
    delivery.lock_token = None
    delivery.delivered_at = None

    if permanent or delivery.attempt_count >= max_attempts:
        delivery.delivery_status = "FAILED"
        delivery.next_attempt_at = None
    else:
        delivery.delivery_status = "PENDING"
        delivery.next_attempt_at = now + timedelta(
            seconds=retry_delay_seconds
        )

    db.flush()

    return True