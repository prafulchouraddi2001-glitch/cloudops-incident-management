from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from cloudops.api.dependencies.auth import require_roles
from cloudops.core.database import get_db
from cloudops.models.user import User
from cloudops.schemas.alert_integration import (
    AlertIntegrationCreate,
    AlertIntegrationCredentialResponse,
    AlertIntegrationResponse,
)
from cloudops.services.alert_integration import (
    AlertIntegrationNotFoundError,
    AlertIntegrationRevokedError,
    ServiceInactiveError,
    ServiceNotFoundError,
    create_integration,
    deactivate_integration,
    list_integrations,
    reactivate_integration,
    retrieve_integration,
    revoke_integration,
    rotate_integration_credential,
)

router = APIRouter(
    prefix="/alert-integrations",
    tags=["Alert Integrations"],
)


@router.post(
    "",
    response_model=AlertIntegrationCredentialResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_alert_integration_endpoint(
    integration_data: AlertIntegrationCreate,
    current_user: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):
    try:
        integration, credential = create_integration(
            db=db,
            service_id=integration_data.service_id,
            name=integration_data.name,
            source=integration_data.source,
            actor_id=current_user.id,
        )

        db.commit()
        db.refresh(integration)

        return {
            "integration": integration,
            "credential": credential,
        }

    except ServiceNotFoundError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Service not found.",
        ) from None

    except ServiceInactiveError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot create an integration for an inactive service.",
        ) from None

    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The alert integration could not be created because of a data conflict.",
        ) from None


@router.get(
    "",
    response_model=list[AlertIntegrationResponse],
)
def get_alert_integrations_endpoint(
    service_id: UUID,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):
    try:
        return list_integrations(
            db=db,
            service_id=service_id,
            limit=limit,
            offset=offset,
        )
    except ServiceNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Service not found.",
        ) from None


@router.get(
    "/{integration_id}",
    response_model=AlertIntegrationResponse,
)
def get_alert_integration_endpoint(
    integration_id: UUID,
    current_user: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):

    try:
        return retrieve_integration(db, integration_id)

    except AlertIntegrationNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Alert integration not found.",
        ) from None


@router.post(
    "/{integration_id}/rotate-credential",
    response_model=AlertIntegrationCredentialResponse,
)
def rotate_alert_integration_credential_endpoint(
    integration_id: UUID,
    current_user: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):
    try:
        integration, credential = rotate_integration_credential(
            db=db,
            integration_id=integration_id,
            actor_id=current_user.id,
        )

        db.commit()
        db.refresh(integration)

        return {
            "integration": integration,
            "credential": credential,
        }

    except AlertIntegrationNotFoundError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Alert integration not found.",
        ) from None

    except AlertIntegrationRevokedError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A revoked integration cannot have its credential rotated.",
        ) from None

    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The integration credential could not be rotated.",
        ) from None


@router.post(
    "/{integration_id}/deactivate",
    response_model=AlertIntegrationResponse,
)
def deactivate_alert_integration_endpoint(
    integration_id: UUID,
    current_user: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):
    try:
        integration = deactivate_integration(
            db=db,
            integration_id=integration_id,
            actor_id=current_user.id,
        )

        db.commit()
        db.refresh(integration)

        return integration

    except AlertIntegrationNotFoundError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Alert integration not found.",
        ) from None

    except AlertIntegrationRevokedError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A revoked integration cannot be deactivated.",
        ) from None


@router.post(
    "/{integration_id}/reactivate",
    response_model=AlertIntegrationResponse,
)
def reactivate_alert_integration_endpoint(
    integration_id: UUID,
    current_user: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):
    try:
        integration = reactivate_integration(
            db=db,
            integration_id=integration_id,
            actor_id=current_user.id,
        )

        db.commit()
        db.refresh(integration)

        return integration

    except AlertIntegrationNotFoundError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Alert integration not found.",
        ) from None

    except AlertIntegrationRevokedError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A revoked integration cannot be reactivated.",
        ) from None


@router.post(
    "/{integration_id}/revoke",
    response_model=AlertIntegrationResponse,
)
def revoke_alert_integration_endpoint(
    integration_id: UUID,
    current_user: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):
    try:
        integration = revoke_integration(
            db=db,
            integration_id=integration_id,
            actor_id=current_user.id,
        )

        db.commit()
        db.refresh(integration)

        return integration

    except AlertIntegrationNotFoundError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Alert integration not found.",
        ) from None
