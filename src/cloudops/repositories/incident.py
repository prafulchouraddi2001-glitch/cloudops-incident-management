
from datetime import datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from cloudops.models.incident import Incident
from cloudops.models.incident_event import IncidentEvent
from cloudops.models.service_operator_assignment import ServiceOperatorAssignment


def get_incident_by_id(
    db: Session,
    incident_id: UUID,
    for_update: bool = False,
) -> Incident | None:
    statement = select(Incident).where(
        Incident.id == incident_id,
    )

    if for_update:
        statement = statement.with_for_update()

    return db.scalar(statement)



def get_incidents(
    db: Session,
    service_id: UUID | None = None,
    status: str | None = None,
    severity: str | None = None,
    operator_id: UUID | None = None,
    start_date: datetime | None = None,
    end_date: datetime | None = None,
    limit: int = 100,
    offset: int = 0,
) -> list[Incident]:
    statement = select(Incident)

    if service_id is not None:
        statement = statement.where(
            Incident.service_id == service_id,
        )

    if status is not None:
        statement = statement.where(
            Incident.status == status,
        )

    if severity is not None:
        statement = statement.where(
            Incident.severity == severity,
        )

    if operator_id is not None:
        statement = statement.join(
            ServiceOperatorAssignment,
            ServiceOperatorAssignment.service_id == Incident.service_id,
        ).where(
            ServiceOperatorAssignment.operator_id == operator_id,
        )

    # Historical date filters
    if start_date is not None:
        statement = statement.where(
            Incident.opened_at >= start_date,
        )

    if end_date is not None:
        statement = statement.where(
            Incident.opened_at <= end_date,
        )

    statement = (
        statement
        .order_by(Incident.opened_at.desc())
        .limit(limit)
        .offset(offset)
    )

    return list(db.scalars(statement).all())



def get_incident_events(
    db: Session,
    incident_id: UUID,
    start_date: datetime | None = None,
    end_date: datetime | None = None,
    limit: int = 100,
    offset: int = 0,
) -> list[IncidentEvent]:
    statement = select(IncidentEvent).where(
        IncidentEvent.incident_id == incident_id,
    )

    if start_date is not None:
        statement = statement.where(
            IncidentEvent.created_at >= start_date,
        )

    if end_date is not None:
        statement = statement.where(
            IncidentEvent.created_at <= end_date,
        )

    statement = (
        statement
        .order_by(
            IncidentEvent.created_at.asc(),
            IncidentEvent.id.asc(),
        )
        .limit(limit)
        .offset(offset)
    )

    return list(db.scalars(statement).all())

def get_incident_summary(
    db: Session,
    service_id: UUID | None = None,
    operator_id: UUID | None = None,
    start_date: datetime | None = None,
    end_date: datetime | None = None,
    severity: str | None = None,
    incident_status: str | None = None,
) -> dict:
    statement = (
        select(
            Incident.severity,
            Incident.status,
            func.count(Incident.id).label("incident_count"),
        )
    )

    if service_id is not None:
        statement = statement.where(
            Incident.service_id == service_id,
        )

    if operator_id is not None:
        statement = statement.join(
            ServiceOperatorAssignment,
            ServiceOperatorAssignment.service_id == Incident.service_id,
        ).where(
            ServiceOperatorAssignment.operator_id == operator_id,
        )

    if start_date is not None:
        statement = statement.where(
            Incident.opened_at >= start_date,
        )

    if end_date is not None:
        statement = statement.where(
            Incident.opened_at <= end_date,
        )

    if severity is not None:
        statement = statement.where(
            Incident.severity == severity,
        )

    if incident_status is not None:
        statement = statement.where(
            Incident.status == incident_status,
        )

    statement = statement.group_by(
        Incident.severity,
        Incident.status,
    )

    rows = db.execute(statement).all()

    by_severity = {
        "LOW": 0,
        "MEDIUM": 0,
        "HIGH": 0,
        "CRITICAL": 0,
    }

    by_status = {
        "OPEN": 0,
        "ACKNOWLEDGED": 0,
        "INVESTIGATING": 0,
        "RESOLVED": 0,
        "CLOSED": 0,
    }

    for row in rows:
        severity_value, status_value, count = row

        by_severity[severity_value] += count
        by_status[status_value] += count

    return {
        "total_incidents": sum(by_severity.values()),
        "by_severity": by_severity,
        "by_status": by_status,
    }

def get_incident_resolution_metrics(
    db: Session,
    service_id: UUID | None = None,
    operator_id: UUID | None = None,
    start_date: datetime | None = None,
    end_date: datetime | None = None,
    severity: str | None = None,
) -> dict:
    duration_seconds = func.extract(
        "epoch",
        Incident.resolved_at - Incident.opened_at,
    )

    statement = select(
        func.count(Incident.id).label("total_resolved_incidents"),
        func.avg(duration_seconds).label(
            "average_resolution_time_seconds",
        ),
        func.percentile_cont(0.5)
        .within_group(duration_seconds)
        .label("median_resolution_time_seconds"),
    ).where(
        Incident.resolved_at.is_not(None),
    )

    if service_id is not None:
        statement = statement.where(
            Incident.service_id == service_id,
        )

    if operator_id is not None:
        statement = statement.join(
            ServiceOperatorAssignment,
            ServiceOperatorAssignment.service_id == Incident.service_id,
        ).where(
            ServiceOperatorAssignment.operator_id == operator_id,
        )

    if start_date is not None:
        statement = statement.where(
            Incident.resolved_at >= start_date,
        )

    if end_date is not None:
        statement = statement.where(
            Incident.resolved_at <= end_date,
        )

    if severity is not None:
        statement = statement.where(
            Incident.severity == severity,
        )

    row = db.execute(statement).one()

    return {
        "total_resolved_incidents": row.total_resolved_incidents,
        "average_resolution_time_seconds": (
            float(row.average_resolution_time_seconds)
            if row.average_resolution_time_seconds is not None
            else None
        ),
        "median_resolution_time_seconds": (
            float(row.median_resolution_time_seconds)
            if row.median_resolution_time_seconds is not None
            else None
        ),
    }