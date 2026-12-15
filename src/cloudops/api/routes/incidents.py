from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from cloudops.api.dependencies.auth import require_roles
from cloudops.core.database import get_db
from cloudops.models.user import User
from cloudops.schemas.incident import (
    IncidentActionRequest,
    IncidentAssignmentRequest,
    IncidentEventResponse,
    IncidentResponse,
)
from cloudops.services.incident import (
    IncidentAssigneeError,
    IncidentNotFoundError,
    IncidentPermissionError,
    IncidentTransitionError,
    acknowledge_incident,
    assign_incident,
    close_incident,
    investigate_incident,
    list_incident_events,
    list_incidents,
    resolve_incident,
    retrieve_incident,
)

router = APIRouter(
    prefix="/incidents",
    tags=["Incidents"],
)


@router.get("", response_model=list[IncidentResponse])
def get_incidents_endpoint(
    service_id: UUID | None = None,
    incident_status: str | None = Query(default=None, alias="status"),
    severity: str | None = None,
    start_date: datetime | None = None,
    end_date: datetime | None = None,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(
        require_roles("ADMIN", "OPERATOR", "VIEWER")
    ),
    db: Session = Depends(get_db),
) -> list[IncidentResponse]:

    if (
        start_date is not None
        and end_date is not None
        and start_date > end_date
    ):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="start_date must not be later than end_date.",
        )

    try:
        return list_incidents(
            db=db,
            actor_id=current_user.id,
            service_id=service_id,
            incident_status=incident_status,
            severity=severity,
            limit=limit,
            offset=offset,
            start_date=start_date,
            end_date=end_date,
        )
    except IncidentPermissionError:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorized to view these incidents.",
        ) from None


@router.get("/{incident_id}", response_model=IncidentResponse)
def get_incident_endpoint(
    incident_id: UUID,
    current_user: User = Depends(
        require_roles("ADMIN", "OPERATOR", "VIEWER")
    ),
    db: Session = Depends(get_db),
) -> IncidentResponse:
    try:
        return retrieve_incident(db, incident_id, current_user.id)
    except IncidentNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Incident not found.",
        ) from None
    except IncidentPermissionError:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorized to view this incident.",
        ) from None


@router.get(
    "/{incident_id}/events",
    response_model=list[IncidentEventResponse],
)
def get_incident_events_endpoint(
    incident_id: UUID,
    start_date: datetime | None = None,
    end_date: datetime | None = None,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(
        require_roles("ADMIN", "OPERATOR", "VIEWER")
    ),
    db: Session = Depends(get_db),
) -> list[IncidentEventResponse]:

    if (
        start_date is not None
        and end_date is not None
        and start_date > end_date
    ):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="start_date must not be later than end_date.",
        )

    try:
        return list_incident_events(
            db=db,
            incident_id=incident_id,
            actor_id=current_user.id,
            start_date=start_date,
            end_date=end_date,
            limit=limit,
            offset=offset,
        )
    except IncidentNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Incident not found.",
        ) from None
    except IncidentPermissionError:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorized to view this incident.",
        ) from None


def _perform_incident_action(
    db: Session,
    action,
    incident_id: UUID,
    current_user: User,
    request: IncidentActionRequest,
) -> IncidentResponse:
    incident = action(
        db=db,
        incident_id=incident_id,
        actor_id=current_user.id,
        description=request.description,
    )
    db.commit()
    db.refresh(incident)
    return incident


def _handle_incident_action_error(db: Session, exc: Exception) -> None:
    db.rollback()

    if isinstance(exc, IncidentNotFoundError):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Incident not found.",
        ) from None

    if isinstance(exc, IncidentPermissionError):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorized to modify this incident.",
        ) from None

    if isinstance(exc, IncidentTransitionError):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from None

    if isinstance(exc, IntegrityError):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The incident update conflicts with existing data.",
        ) from None

    raise exc


@router.post(
    "/{incident_id}/acknowledge",
    response_model=IncidentResponse,
)
def acknowledge_incident_endpoint(
    incident_id: UUID,
    request: IncidentActionRequest,
    current_user: User = Depends(require_roles("ADMIN", "OPERATOR")),
    db: Session = Depends(get_db),
) -> IncidentResponse:
    try:
        return _perform_incident_action(
            db, acknowledge_incident, incident_id, current_user, request
        )
    except (
        IncidentNotFoundError,
        IncidentPermissionError,
        IncidentTransitionError,
        IntegrityError,
    ) as exc:
        _handle_incident_action_error(db, exc)


@router.post(
    "/{incident_id}/investigate",
    response_model=IncidentResponse,
)
def investigate_incident_endpoint(
    incident_id: UUID,
    request: IncidentActionRequest,
    current_user: User = Depends(require_roles("ADMIN", "OPERATOR")),
    db: Session = Depends(get_db),
) -> IncidentResponse:
    try:
        return _perform_incident_action(
            db, investigate_incident, incident_id, current_user, request
        )
    except (
        IncidentNotFoundError,
        IncidentPermissionError,
        IncidentTransitionError,
        IntegrityError,
    ) as exc:
        _handle_incident_action_error(db, exc)


@router.post(
    "/{incident_id}/resolve",
    response_model=IncidentResponse,
)
def resolve_incident_endpoint(
    incident_id: UUID,
    request: IncidentActionRequest,
    current_user: User = Depends(require_roles("ADMIN", "OPERATOR")),
    db: Session = Depends(get_db),
) -> IncidentResponse:
    try:
        return _perform_incident_action(
            db, resolve_incident, incident_id, current_user, request
        )
    except (
        IncidentNotFoundError,
        IncidentPermissionError,
        IncidentTransitionError,
        IntegrityError,
    ) as exc:
        _handle_incident_action_error(db, exc)


@router.post(
    "/{incident_id}/close",
    response_model=IncidentResponse,
)
def close_incident_endpoint(
    incident_id: UUID,
    request: IncidentActionRequest,
    current_user: User = Depends(require_roles("ADMIN", "OPERATOR")),
    db: Session = Depends(get_db),
) -> IncidentResponse:
    try:
        return _perform_incident_action(
            db, close_incident, incident_id, current_user, request
        )
    except (
        IncidentNotFoundError,
        IncidentPermissionError,
        IncidentTransitionError,
        IntegrityError,
    ) as exc:
        _handle_incident_action_error(db, exc)


@router.patch(
    "/{incident_id}/assignment",
    response_model=IncidentResponse,
)
def assign_incident_endpoint(
    incident_id: UUID,
    request: IncidentAssignmentRequest,
    current_user: User = Depends(require_roles("ADMIN", "OPERATOR")),
    db: Session = Depends(get_db),
) -> IncidentResponse:
    try:
        incident = assign_incident(
            db=db,
            incident_id=incident_id,
            assignee_id=request.assignee_id,
            actor_id=current_user.id,
        )
        db.commit()
        db.refresh(incident)
        return incident
    except IncidentNotFoundError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Incident not found.",
        ) from None
    except IncidentPermissionError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorized to assign this incident.",
        ) from None
    except IncidentAssigneeError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from None
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The incident assignment conflicts with existing data.",
        ) from None
