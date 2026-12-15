
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from cloudops.models.incident import Incident
from cloudops.models.incident_event import IncidentEvent
from cloudops.models.role import Role
from cloudops.models.user import User
from cloudops.models.user_role import UserRole
from cloudops.repositories.audit import create_audit_log
from cloudops.repositories.incident import (
    get_incident_by_id,
    get_incident_events,
    get_incidents,
)
from cloudops.repositories.service_operator_assignment import get_assignment
from cloudops.services.notification import (
    create_incident_event_notifications,
)


class IncidentNotFoundError(Exception):
    """Raised when the requested incident does not exist."""


class IncidentPermissionError(Exception):
    """Raised when a user cannot access or modify an incident."""


class IncidentTransitionError(Exception):
    """Raised when an incident lifecycle transition is invalid."""


class IncidentAssigneeError(Exception):
    """Raised when an incident assignee is invalid."""


def _get_user_roles(db: Session, user_id: UUID) -> set[str]:
    statement = (
        select(Role.name)
        .join(UserRole, UserRole.role_id == Role.id)
        .where(UserRole.user_id == user_id)
    )
    return set(db.scalars(statement).all())



def _ensure_incident_permission(
    db: Session,
    incident: Incident,
    actor_id: UUID,
    *,
    modify: bool,
) -> None:
    roles = _get_user_roles(db, actor_id)

    if "ADMIN" in roles:
        return

    if "OPERATOR" in roles:
        assignment = get_assignment(
            db=db,
            service_id=incident.service_id,
            operator_id=actor_id,
        )

        if assignment is not None:
            return

        raise IncidentPermissionError(
            "The operator is not assigned to this incident's service."
        )

    if not modify and "VIEWER" in roles:
        return

    raise IncidentPermissionError(
        "You do not have permission to access this incident."
    )



def _get_incident(
    db: Session,
    incident_id: UUID,
    *,
    for_update: bool = False,
) -> Incident:
    incident = get_incident_by_id(
        db=db,
        incident_id=incident_id,
        for_update=for_update,
    )
    if incident is None:
        raise IncidentNotFoundError("Incident not found.")
    return incident



def list_incidents(
    db: Session,
    actor_id: UUID,
    service_id: UUID | None = None,
    incident_status: str | None = None,
    severity: str | None = None,
    start_date: datetime | None = None,
    end_date: datetime | None = None,
    limit: int = 100,
    offset: int = 0,
) -> list[Incident]:
    if (
        start_date is not None
        and end_date is not None
        and start_date > end_date
    ):
        raise ValueError("start_date must not be later than end_date.")

    roles = _get_user_roles(db, actor_id)

    if "ADMIN" in roles:
        operator_id = None
    elif "OPERATOR" in roles:
        operator_id = actor_id
    elif "VIEWER" in roles:
        operator_id = None
    else:
        raise IncidentPermissionError("You cannot view incidents.")

    return get_incidents(
        db=db,
        service_id=service_id,
        status=incident_status,
        severity=severity,
        operator_id=operator_id,
        limit=limit,
        offset=offset,
        start_date=start_date,
        end_date=end_date,
    )


def retrieve_incident(
    db: Session,
    incident_id: UUID,
    actor_id: UUID,
) -> Incident:
    incident = _get_incident(db, incident_id)
    _ensure_incident_permission(
        db,
        incident,
        actor_id,
        modify=False,
    )
    return incident


def list_incident_events(
    db: Session,
    incident_id: UUID,
    actor_id: UUID,
    start_date: datetime | None = None,
    end_date: datetime | None = None,
    limit: int = 100,
    offset: int = 0,
) -> list[IncidentEvent]:
    if (
        start_date is not None
        and end_date is not None
        and start_date > end_date
    ):
        raise ValueError("start_date must not be later than end_date.")

    incident = retrieve_incident(db, incident_id, actor_id)

    return get_incident_events(
        db=db,
        incident_id=incident.id,
        start_date=start_date,
        end_date=end_date,
        limit=limit,
        offset=offset,
    )


def _record_event(
    db: Session,
    incident: Incident,
    actor_id: UUID,
    event_type: str,
    description: str | None,
    previous_status: str | None,
    new_status: str | None,
    metadata: dict | None = None,
) -> IncidentEvent:
    event = IncidentEvent(
        incident_id=incident.id,
        actor_id=actor_id,
        event_type=event_type,
        previous_status=previous_status,
        new_status=new_status,
        description=description,
        metadata_=metadata or {},
    )
    db.add(event)
    db.flush()

    create_incident_event_notifications(
        db=db,
        incident=incident,
        event=event,
    )

    return event

def _record_audit(
    db: Session,
    incident: Incident,
    actor_id: UUID,
    action: str,
    metadata: dict | None = None,
) -> None:
    create_audit_log(
        db=db,
        actor_id=actor_id,
        action=action,
        resource_type="INCIDENT",
        resource_id=incident.id,
        metadata=metadata or {},
    )


def _transition_incident(
    db: Session,
    incident_id: UUID,
    actor_id: UUID,
    allowed_statuses: set[str],
    new_status: str,
    event_type: str,
    audit_action: str,
    description: str | None,
) -> Incident:
    incident = _get_incident(db, incident_id, for_update=True)
    _ensure_incident_permission(
        db,
        incident,
        actor_id,
        modify=True,
    )

    previous_status = incident.status
    if previous_status not in allowed_statuses:
        raise IncidentTransitionError(
            f"Cannot transition incident from {previous_status} to {new_status}."
        )

    now = datetime.now(UTC)

    incident.status = new_status

    if new_status == "ACKNOWLEDGED":
        incident.acknowledged_at = now
    elif new_status == "INVESTIGATING":
        if incident.acknowledged_at is None:
            incident.acknowledged_at = now
    elif new_status == "RESOLVED":
        incident.resolved_at = now
    elif new_status == "CLOSED":
        incident.closed_at = now

    _record_event(
        db=db,
        incident=incident,
        actor_id=actor_id,
        event_type=event_type,
        description=description,
        previous_status=previous_status,
        new_status=new_status,
    )

    _record_audit(
        db=db,
        incident=incident,
        actor_id=actor_id,
        action=audit_action,
        metadata={
            "previous_status": previous_status,
            "new_status": new_status,
        },
    )

    db.flush()
    return incident


def acknowledge_incident(
    db: Session,
    incident_id: UUID,
    actor_id: UUID,
    description: str | None = None,
) -> Incident:
    return _transition_incident(
        db,
        incident_id,
        actor_id,
        {"OPEN"},
        "ACKNOWLEDGED",
        "INCIDENT_ACKNOWLEDGED",
        "INCIDENT_ACKNOWLEDGED",
        description,
    )


def investigate_incident(
    db: Session,
    incident_id: UUID,
    actor_id: UUID,
    description: str | None = None,
) -> Incident:
    return _transition_incident(
        db,
        incident_id,
        actor_id,
        {"ACKNOWLEDGED"},
        "INVESTIGATING",
        "INCIDENT_INVESTIGATION_STARTED",
        "INCIDENT_INVESTIGATION_STARTED",
        description,
    )


def resolve_incident(
    db: Session,
    incident_id: UUID,
    actor_id: UUID,
    description: str | None = None,
) -> Incident:
    return _transition_incident(
        db,
        incident_id,
        actor_id,
        {"OPEN", "ACKNOWLEDGED", "INVESTIGATING"},
        "RESOLVED",
        "INCIDENT_RESOLVED",
        "INCIDENT_RESOLVED",
        description,
    )


def close_incident(
    db: Session,
    incident_id: UUID,
    actor_id: UUID,
    description: str | None = None,
) -> Incident:
    return _transition_incident(
        db,
        incident_id,
        actor_id,
        {"RESOLVED"},
        "CLOSED",
        "INCIDENT_CLOSED",
        "INCIDENT_CLOSED",
        description,
    )


def assign_incident(
    db: Session,
    incident_id: UUID,
    assignee_id: UUID,
    actor_id: UUID,
) -> Incident:
    incident = _get_incident(db, incident_id, for_update=True)
    _ensure_incident_permission(
        db,
        incident,
        actor_id,
        modify=True,
    )

    assignee = db.get(User, assignee_id)
    if assignee is None or not assignee.is_active:
        raise IncidentAssigneeError("The selected assignee is not active.")

    assignee_roles = _get_user_roles(db, assignee_id)
    if "OPERATOR" not in assignee_roles:
        raise IncidentAssigneeError(
            "The selected assignee must have the OPERATOR role."
        )

    assignment = get_assignment(
        db=db,
        service_id=incident.service_id,
        operator_id=assignee_id,
    )
    if assignment is None:
        raise IncidentAssigneeError(
            "The selected operator is not assigned to this service."
        )

    previous_assignee = incident.assigned_to
    incident.assigned_to = assignee_id

    _record_event(
        db=db,
        incident=incident,
        actor_id=actor_id,
        event_type="INCIDENT_ASSIGNED",
        description="Incident assignment updated.",
        previous_status=None,
        new_status=None,
        metadata={
            "previous_assignee": (
                str(previous_assignee) if previous_assignee else None
            ),
            "new_assignee": str(assignee_id),
        },
    )

    _record_audit(
        db=db,
        incident=incident,
        actor_id=actor_id,
        action="INCIDENT_ASSIGNED",
        metadata={
            "previous_assignee": (
                str(previous_assignee) if previous_assignee else None
            ),
            "new_assignee": str(assignee_id),
        },
    )

    db.flush()
    return incident
