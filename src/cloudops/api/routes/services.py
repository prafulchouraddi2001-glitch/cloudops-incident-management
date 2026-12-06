
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from cloudops.api.dependencies.auth import require_roles
from cloudops.core.database import get_db
from cloudops.models.service import Service
from cloudops.models.user import User
from cloudops.schemas.service import ServiceCreate, ServiceResponse
from cloudops.services.service import (
    ServiceSlugAlreadyExistsError,
    list_services,
    register_service,
    retrieve_service,
)

router = APIRouter(
    prefix="/services",
    tags=["Services"],
)


@router.post(
    "",
    response_model=ServiceResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_service_endpoint(
    service_data: ServiceCreate,
    current_user: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
) -> Service:
    try:
        service = register_service(
            db=db,
            service_data=service_data,
            owner_id=current_user.id,
        )

        db.commit()
        db.refresh(service)

        return service

    except ServiceSlugAlreadyExistsError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A service with this slug already exists.",
        ) from None

    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The service could not be created because of a data conflict.",
        ) from None


@router.get(
    "",
    response_model=list[ServiceResponse],
)
def get_services_endpoint(
    current_user: User = Depends(
        require_roles("ADMIN", "OPERATOR", "VIEWER")
    ),
    db: Session = Depends(get_db),
) -> list[Service]:
    return list_services(db)


@router.get(
    "/{service_id}",
    response_model=ServiceResponse,
)
def get_service_endpoint(
    service_id: UUID,
    current_user: User = Depends(
        require_roles("ADMIN", "OPERATOR", "VIEWER")
    ),
    db: Session = Depends(get_db),
) -> Service:
    service = retrieve_service(db, service_id)

    if service is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Service not found.",
        )

    return service
