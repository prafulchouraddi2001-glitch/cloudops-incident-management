
from datetime import datetime
from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    Header,
    HTTPException,
    Query,
    status,
)
from redis.exceptions import RedisError
from sqlalchemy.orm import Session

from cloudops.api.dependencies.auth import require_roles
from cloudops.core.database import get_db
from cloudops.models.user import User
from cloudops.schemas.alert import AlertResponse
from cloudops.schemas.alert_ingestion import AlertIngestionRequest
from cloudops.services.alert import (
    AlertNotFoundError,
    AlertPermissionError,
    list_alerts,
    retrieve_alert,
)
from cloudops.services.alert_ingestion import (
    AlertIdempotencyError,
    AlertRateLimitExceededError,
    AlertSourceMismatchError,
    ingest_external_alert,
)
from cloudops.services.alert_integration import (
    AlertIntegrationInactiveError,
    AlertIntegrationRevokedError,
    InvalidAlertIntegrationCredentialError,
)

router = APIRouter(
    prefix="/alerts",
    tags=["Alerts"],
)


@router.post(
    "/ingest",
    response_model=AlertResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def ingest_external_alert_endpoint(
    request: AlertIngestionRequest,
    integration_key: str | None = Header(
        default=None,
        alias="X-Integration-Key",
    ),
    idempotency_key: str | None = Header(
        default=None,
        alias="Idempotency-Key",
    ),
    db: Session = Depends(get_db),
):
    try:
        alert, _ = ingest_external_alert(
            db=db,
            credential=integration_key or "",
            request=request,
            idempotency_key=idempotency_key,
        )
        db.commit()
        return alert

    except InvalidAlertIntegrationCredentialError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid integration credential.",
        ) from None

    except (
        AlertIntegrationInactiveError,
        AlertIntegrationRevokedError,
    ) as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from None

    except (
        AlertSourceMismatchError,
        AlertIdempotencyError,
    ) as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from None

    except AlertRateLimitExceededError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=str(exc),
            headers={"Retry-After": str(exc.retry_after_seconds)},
        ) from None

    except RedisError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Alert ingestion is temporarily unavailable.",
        ) from None


@router.get(
    "",
    response_model=list[AlertResponse],
)
def get_alerts_endpoint(
    service_id: UUID | None = None,
    incident_id: UUID | None = None,
    severity: str | None = None,
    processing_status: str | None = None,
    source_type: str | None = None,
    start_date: datetime | None = None,
    end_date: datetime | None = None,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(
        require_roles("ADMIN", "OPERATOR", "VIEWER")
    ),
    db: Session = Depends(get_db),
):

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
        return list_alerts(
            db=db,
            actor_id=current_user.id,
            service_id=service_id,
            incident_id=incident_id,
            severity=severity,
            processing_status=processing_status,
            source_type=source_type,
            limit=limit,
            offset=offset,
            start_date=start_date,
            end_date=end_date,
        )

    except AlertPermissionError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from None


@router.get(
    "/{alert_id}",
    response_model=AlertResponse,
)
def get_alert_endpoint(
    alert_id: UUID,
    current_user: User = Depends(
        require_roles("ADMIN", "OPERATOR", "VIEWER")
    ),
    db: Session = Depends(get_db),
):
    try:
        return retrieve_alert(
            db=db,
            alert_id=alert_id,
            actor_id=current_user.id,
        )

    except AlertNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Alert not found.",
        ) from None

    except AlertPermissionError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from None
