from datetime import datetime
from uuid import UUID

from sqlalchemy.orm import Session

from cloudops.repositories.incident import (
    get_incident_resolution_metrics,
    get_incident_summary,
)
from cloudops.services.incident import IncidentPermissionError, _get_user_roles


def get_incident_summary_report(
    db: Session,
    actor_id: UUID,
    service_id: UUID | None = None,
    severity: str | None = None,
    incident_status: str | None = None,
    start_date: datetime | None = None,
    end_date: datetime | None = None,
) -> dict:
    roles = _get_user_roles(db, actor_id)

    if "ADMIN" in roles:
        operator_id = None
    elif "OPERATOR" in roles:
        operator_id = actor_id
    elif "VIEWER" in roles:
        operator_id = None
    else:
        raise IncidentPermissionError(
            "You cannot view incident analytics."
        )

    if start_date is not None and end_date is not None:
        if start_date > end_date:
            raise ValueError("start_date cannot be later than end_date.")

    summary = get_incident_summary(
        db=db,
        service_id=service_id,
        operator_id=operator_id,
        start_date=start_date,
        end_date=end_date,
        severity=severity,
        incident_status=incident_status,
    )

    return summary

def get_incident_resolution_metrics_report(
    db: Session,
    actor_id: UUID,
    service_id: UUID | None = None,
    severity: str | None = None,
    start_date: datetime | None = None,
    end_date: datetime | None = None,
) -> dict:
    roles = _get_user_roles(db, actor_id)

    if "ADMIN" in roles:
        operator_id = None
    elif "OPERATOR" in roles:
        operator_id = actor_id
    elif "VIEWER" in roles:
        operator_id = None
    else:
        raise IncidentPermissionError(
            "You cannot view incident analytics."
        )

    if (
        start_date is not None
        and end_date is not None
        and start_date > end_date
    ):
        raise ValueError(
            "start_date cannot be later than end_date."
        )

    return get_incident_resolution_metrics(
        db=db,
        service_id=service_id,
        operator_id=operator_id,
        start_date=start_date,
        end_date=end_date,
        severity=severity,
    )