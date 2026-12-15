from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from cloudops.api.dependencies.auth import require_roles
from cloudops.core.database import get_db
from cloudops.models.user import User
from cloudops.schemas.analytics import (
    IncidentResolutionMetricsResponse,
    IncidentSummaryResponse,
)
from cloudops.services.analytics import (
    get_incident_resolution_metrics_report,
    get_incident_summary_report,
)
from cloudops.services.incident import IncidentPermissionError

router = APIRouter(
    prefix="/analytics",
    tags=["Analytics"],
)


@router.get(
    "/incidents/summary",
    response_model=IncidentSummaryResponse,
)
def get_incident_summary_endpoint(
    service_id: UUID | None = None,
    severity: str | None = None,
    incident_status: str | None = Query(default=None, alias="status"),
    start_date: datetime | None = None,
    end_date: datetime | None = None,
    current_user: User = Depends(
        require_roles("ADMIN", "OPERATOR", "VIEWER")
    ),
    db: Session = Depends(get_db),
) -> IncidentSummaryResponse:
    if start_date is not None and start_date.tzinfo is None:
        start_date = start_date.replace(tzinfo=UTC)

    if end_date is not None and end_date.tzinfo is None:
        end_date = end_date.replace(tzinfo=UTC)

    try:
        return get_incident_summary_report(
            db=db,
            actor_id=current_user.id,
            service_id=service_id,
            severity=severity,
            incident_status=incident_status,
            start_date=start_date,
            end_date=end_date,
        )
    except IncidentPermissionError:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorized to view incident analytics.",
        ) from None
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from None

@router.get(
    "/incidents/resolution-metrics",
    response_model=IncidentResolutionMetricsResponse,
)
def get_incident_resolution_metrics_endpoint(
    service_id: UUID | None = None,
    severity: str | None = None,
    start_date: datetime | None = None,
    end_date: datetime | None = None,
    current_user: User = Depends(
        require_roles("ADMIN", "OPERATOR", "VIEWER")
    ),
    db: Session = Depends(get_db),
) -> IncidentResolutionMetricsResponse:
    if start_date is not None and start_date.tzinfo is None:
        start_date = start_date.replace(tzinfo=UTC)

    if end_date is not None and end_date.tzinfo is None:
        end_date = end_date.replace(tzinfo=UTC)

    try:
        return get_incident_resolution_metrics_report(
            db=db,
            actor_id=current_user.id,
            service_id=service_id,
            severity=severity,
            start_date=start_date,
            end_date=end_date,
        )
    except IncidentPermissionError:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorized to view incident analytics.",
        ) from None
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from None