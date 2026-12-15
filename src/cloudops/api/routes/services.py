
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from cloudops.api.dependencies.auth import require_roles
from cloudops.core.database import get_db
from cloudops.models.service import Service
from cloudops.models.user import User
from cloudops.schemas.service import (
    ServiceCreate,
    ServiceOperatorAssignmentResponse,
    ServiceResponse,
    ServiceUpdate,
)
from cloudops.services.service import (
    ServiceNotFoundError as ServiceLifecycleNotFoundError,
)
from cloudops.services.service import (
    ServiceSlugAlreadyExistsError,
    ServiceUpdateForbiddenError,
    deactivate_service,
    list_services,
    reactivate_service,
    register_service,
    retrieve_service,
    update_service_configuration,
)
from cloudops.services.service_operator_assignment import (
    AssignmentAlreadyExistsError,
    AssignmentNotFoundError,
    OperatorNotFoundError,
    ServiceNotFoundError,
    UserIsNotOperatorError,
    assign_operator,
    list_service_operators,
    remove_operator_assignment,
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
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(
        require_roles("ADMIN", "OPERATOR", "VIEWER")
    ),
    db: Session = Depends(get_db),
) -> list[Service]:
    return list_services(
        db,
        limit=limit,
        offset=offset,
    )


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


@router.patch(
    "/{service_id}",
    response_model=ServiceResponse,
)
def update_service_endpoint(
    service_id: UUID,
    service_data: ServiceUpdate,
    current_user: User = Depends(
        require_roles("ADMIN", "OPERATOR")
    ),
    db: Session = Depends(get_db),
) -> Service:
    try:
        service = update_service_configuration(
            db=db,
            service_id=service_id,
            service_data=service_data,
            actor_id=current_user.id,
        )

        db.commit()
        db.refresh(service)

        return service

    except ServiceLifecycleNotFoundError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Service not found.",
        ) from None

    except ServiceUpdateForbiddenError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorized to update this service.",
        ) from None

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
            detail="The service could not be updated because of a data conflict.",
        ) from None


@router.post(
    "/{service_id}/operators/{operator_id}",
    response_model=ServiceOperatorAssignmentResponse,
    status_code=status.HTTP_201_CREATED,
)
def assign_operator_endpoint(
    service_id: UUID,
    operator_id: UUID,
    current_user: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
) -> ServiceOperatorAssignmentResponse:
    try:
        assignment = assign_operator(
            db=db,
            service_id=service_id,
            operator_id=operator_id,
            assigned_by=current_user.id,
        )

        db.commit()
        db.refresh(assignment)

        return assignment

    except ServiceNotFoundError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Service not found.",
        ) from None

    except OperatorNotFoundError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Operator not found or inactive.",
        ) from None

    except UserIsNotOperatorError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="The selected user does not have the OPERATOR role.",
        ) from None

    except AssignmentAlreadyExistsError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This operator is already assigned to the service.",
        ) from None

    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The operator assignment could not be created because of a data conflict.",
        ) from None


@router.get(
    "/{service_id}/operators",
    response_model=list[ServiceOperatorAssignmentResponse],
)
def get_service_operators_endpoint(
    service_id: UUID,
    current_user: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
) -> list[ServiceOperatorAssignmentResponse]:
    try:
        return list_service_operators(db, service_id)

    except ServiceNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Service not found.",
        ) from None


@router.delete(
    "/{service_id}/operators/{operator_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def remove_operator_assignment_endpoint(
    service_id: UUID,
    operator_id: UUID,
    current_user: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
) -> Response:
    try:
        remove_operator_assignment(
            db=db,
            service_id=service_id,
            operator_id=operator_id,
            removed_by=current_user.id,
        )

        db.commit()

        return Response(status_code=status.HTTP_204_NO_CONTENT)

    except AssignmentNotFoundError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="The operator is not assigned to this service.",
        ) from None

    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The operator assignment could not be removed because of a data conflict.",
        ) from None

@router.delete(
    "/{service_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def deactivate_service_endpoint(
    service_id: UUID,
    current_user: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
) -> Response:
    try:
        deactivate_service(
            db=db,
            service_id=service_id,
            actor_id=current_user.id,
        )

        db.commit()

        return Response(status_code=status.HTTP_204_NO_CONTENT)

    except ServiceLifecycleNotFoundError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Service not found.",
        ) from None

@router.post(
    "/{service_id}/reactivate",
    response_model=ServiceResponse,
)
def reactivate_service_endpoint(
    service_id: UUID,
    current_user: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
) -> Service:
    try:
        service = reactivate_service(
            db=db,
            service_id=service_id,
            actor_id=current_user.id,
        )

        db.commit()
        db.refresh(service)

        return service

    except ServiceLifecycleNotFoundError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Service not found.",
        ) from None