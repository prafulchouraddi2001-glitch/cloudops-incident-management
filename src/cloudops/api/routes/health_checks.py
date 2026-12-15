from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from cloudops.api.dependencies.auth import require_roles
from cloudops.core.database import get_db
from cloudops.models.user import User
from cloudops.schemas.health_check import (
    HealthCheckConfigCreate,
    HealthCheckConfigResponse,
    HealthCheckConfigUpdate,
    HealthCheckResultResponse,
    HealthCheckSummaryResponse,
)
from cloudops.services.health_check import (
    HealthCheckConfigAlreadyExistsError,
    HealthCheckConfigNotFoundError,
    HealthCheckPermissionError,
    HealthCheckServiceInactiveError,
    HealthCheckServiceNotFoundError,
    create_health_check,
    delete_health_check,
    get_service_health_summary,
    list_health_check_results,
    list_health_checks,
    retrieve_health_check,
    update_health_check,
)

router = APIRouter(
    prefix="/services/{service_id}/health-checks",
    tags=["Health Checks"],
)


@router.post(
    "",
    response_model=HealthCheckConfigResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_health_check_endpoint(
    service_id: UUID,
    config_data: HealthCheckConfigCreate,
    current_user: User = Depends(require_roles("ADMIN", "OPERATOR")),
    db: Session = Depends(get_db),
) -> HealthCheckConfigResponse:
    try:
        config = create_health_check(
            db=db,
            service_id=service_id,
            config_data=config_data,
            actor_id=current_user.id,
        )

        db.commit()
        db.refresh(config)

        return config

    except HealthCheckServiceNotFoundError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Service not found.",
        ) from None

    except HealthCheckServiceInactiveError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Health checks cannot be configured for an inactive service.",
        ) from None

    except HealthCheckPermissionError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorized to configure health checks for this service.",
        ) from None

    except HealthCheckConfigAlreadyExistsError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A health check with this name already exists.",
        ) from None

    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The health-check configuration conflicts with existing data.",
        ) from None


@router.get(
    "",
    response_model=list[HealthCheckConfigResponse],
)
def get_health_checks_endpoint(
    service_id: UUID,
    current_user: User = Depends(require_roles("ADMIN", "OPERATOR", "VIEWER")),
    db: Session = Depends(get_db),
) -> list[HealthCheckConfigResponse]:
    try:
        return list_health_checks(
            db,
            service_id,
            current_user.id,
        )

    except HealthCheckPermissionError:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to access this service's health checks.",
        ) from None

    except HealthCheckServiceNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Service not found.",
        ) from None


@router.get(
    "/results",
    response_model=list[HealthCheckResultResponse],
)
def get_health_check_results_endpoint(
    service_id: UUID,
    config_id: UUID | None = None,
    limit: int = Query(default=100, ge=1, le=500),
    current_user: User = Depends(require_roles("ADMIN", "OPERATOR", "VIEWER")),
    db: Session = Depends(get_db),
    start_date: datetime | None = None,
    end_date: datetime | None = None,
    offset: int = Query(default=0, ge=0),
) -> list[HealthCheckResultResponse]:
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
        return list_health_check_results(
            db=db,
            service_id=service_id,
            actor_id=current_user.id,
            config_id=config_id,
            limit=limit,
            offset=offset,
            start_date=start_date,
            end_date=end_date,
        )
    except HealthCheckPermissionError:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to access this service's health checks.",
        ) from None

    except HealthCheckServiceNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Service not found.",
        ) from None
    except HealthCheckConfigNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Health-check configuration not found.",
        ) from None

@router.get(
    "/summary",
    response_model=HealthCheckSummaryResponse,
)

def get_health_check_summary_endpoint(
    service_id: UUID,
    current_user: User = Depends(require_roles("ADMIN", "OPERATOR", "VIEWER")),
    db: Session = Depends(get_db),
) -> HealthCheckSummaryResponse:
    try:
        return get_service_health_summary(
            db=db,
            service_id=service_id,
            actor_id=current_user.id,
        )

    except HealthCheckPermissionError:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to access this service's health checks.",
        ) from None

    except HealthCheckServiceNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Service not found.",
        ) from None

@router.get(
    "/{check_id}",
    response_model=HealthCheckConfigResponse,
)

def get_health_check_endpoint(
    service_id: UUID,
    check_id: UUID,
    current_user: User = Depends(require_roles("ADMIN", "OPERATOR", "VIEWER")),
    db: Session = Depends(get_db),
) -> HealthCheckConfigResponse:
    try:
        return retrieve_health_check(
            db,
            service_id,
            check_id,
            current_user.id,
        )
    except HealthCheckPermissionError:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to access this service's health checks.",
        ) from None

    except HealthCheckServiceNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Service not found.",
        ) from None

    except HealthCheckConfigNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Health-check configuration not found.",
        ) from None


@router.patch(
    "/{check_id}",
    response_model=HealthCheckConfigResponse,
)
def update_health_check_endpoint(
    service_id: UUID,
    check_id: UUID,
    config_data: HealthCheckConfigUpdate,
    current_user: User = Depends(require_roles("ADMIN", "OPERATOR")),
    db: Session = Depends(get_db),
) -> HealthCheckConfigResponse:
    try:
        config = update_health_check(
            db=db,
            service_id=service_id,
            config_id=check_id,
            config_data=config_data,
            actor_id=current_user.id,
        )

        db.commit()
        db.refresh(config)

        return config

    except HealthCheckServiceNotFoundError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Service not found.",
        ) from None

    except HealthCheckConfigNotFoundError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Health-check configuration not found.",
        ) from None

    except HealthCheckServiceInactiveError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Health checks cannot be modified for an inactive service.",
        ) from None

    except HealthCheckPermissionError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorized to configure health checks for this service.",
        ) from None

    except HealthCheckConfigAlreadyExistsError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A health check with this name already exists.",
        ) from None

    except ValueError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from None

    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The health-check configuration conflicts with existing data.",
        ) from None


@router.delete(
    "/{check_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_health_check_endpoint(
    service_id: UUID,
    check_id: UUID,
    current_user: User = Depends(require_roles("ADMIN", "OPERATOR")),
    db: Session = Depends(get_db),
) -> Response:
    try:
        delete_health_check(
            db=db,
            service_id=service_id,
            config_id=check_id,
            actor_id=current_user.id,
        )

        db.commit()

        return Response(status_code=status.HTTP_204_NO_CONTENT)

    except HealthCheckServiceNotFoundError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Service not found.",
        ) from None

    except HealthCheckConfigNotFoundError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Health-check configuration not found.",
        ) from None

    except HealthCheckServiceInactiveError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Health checks cannot be deleted from an inactive service.",
        ) from None

    except HealthCheckPermissionError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorized to configure health checks for this service.",
        ) from None

    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The health-check configuration could not be deleted.",
        ) from None
