from datetime import datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from cloudops.models.role import Role
from cloudops.models.user_role import UserRole
from cloudops.repositories.alert import (
    get_alert_by_id,
    get_alerts,
)
from cloudops.repositories.service_operator_assignment import get_assignment


class AlertNotFoundError(Exception):
    """Raised when an alert cannot be found."""


class AlertPermissionError(Exception):
    """Raised when a user cannot access an alert."""


def _get_user_roles(
    db: Session,
    user_id: UUID,
) -> set[str]:
    statement = (
        select(Role.name)
        .join(UserRole, UserRole.role_id == Role.id)
        .where(UserRole.user_id == user_id)
    )

    return set(db.scalars(statement).all())


def list_alerts(
    db: Session,
    actor_id: UUID,
    service_id: UUID | None = None,
    incident_id: UUID | None = None,
    severity: str | None = None,
    processing_status: str | None = None,
    source_type: str | None = None,
    limit: int = 100,
    offset: int = 0,
    start_date: datetime | None = None,
    end_date: datetime | None = None,
):
    if (
        start_date is not None
        and end_date is not None
        and start_date > end_date
    ):
        raise ValueError("start_date must not be later than end_date.")

    roles = _get_user_roles(db, actor_id)

    if "ADMIN" in roles or "VIEWER" in roles:
        operator_id = None

    elif "OPERATOR" in roles:
        operator_id = actor_id

    else:
        raise AlertPermissionError(
            "You do not have permission to access alerts."
        )

    return get_alerts(
        db=db,
        service_id=service_id,
        incident_id=incident_id,
        severity=severity,
        processing_status=processing_status,
        source_type=source_type,
        operator_id=operator_id,
        limit=limit,
        offset=offset,
        start_date=start_date,
        end_date=end_date,
    )


def retrieve_alert(
    db: Session,
    alert_id: UUID,
    actor_id: UUID,
):
    alert = get_alert_by_id(db, alert_id)

    if alert is None:
        raise AlertNotFoundError(
            f"Alert '{alert_id}' was not found."
        )

    roles = _get_user_roles(db, actor_id)

    if "ADMIN" in roles or "VIEWER" in roles:
        return alert

    if "OPERATOR" in roles:
        assignment = get_assignment(
            db=db,
            service_id=alert.service_id,
            operator_id=actor_id,
        )

        if assignment is not None:
            return alert

    raise AlertPermissionError(
        "You do not have permission to access this alert."
    )