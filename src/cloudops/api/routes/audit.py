
from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from cloudops.api.dependencies.auth import require_roles
from cloudops.core.database import get_db
from cloudops.models.user import User
from cloudops.schemas.audit import AuditLogResponse
from cloudops.services.audit import (
    AuditLogNotFoundError,
    list_audit_logs,
    retrieve_audit_log,
)

router = APIRouter(
    prefix="/audit-logs",
    tags=["Audit Logs"],
)


@router.get("", response_model=list[AuditLogResponse])
def get_audit_logs_endpoint(
    actor_filter: UUID | None = Query(default=None, alias="actor_id"),
    action: str | None = None,
    resource_type: str | None = None,
    created_after: datetime | None = None,
    created_before: datetime | None = None,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
) -> list[AuditLogResponse]:
    try:
        audit_logs = list_audit_logs(
            db=db,
            actor_id=current_user.id,
            actor_filter=actor_filter,
            action=action,
            resource_type=resource_type,
            created_after=created_after,
            created_before=created_before,
            limit=limit,
            offset=offset,
        )
        db.commit()
        return audit_logs
    except Exception:
        db.rollback()
        raise


@router.get("/{audit_id}", response_model=AuditLogResponse)
def get_audit_log_endpoint(
    audit_id: UUID,
    current_user: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
) -> AuditLogResponse:
    try:
        audit_log = retrieve_audit_log(
            db=db,
            audit_id=audit_id,
            actor_id=current_user.id,
        )
        db.commit()
        return audit_log
    except AuditLogNotFoundError:
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Audit log not found.",
        ) from None
    except Exception:
        db.rollback()
        raise
