from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from cloudops.models.audit_log import AuditLog


def create_audit_log(
    db: Session,
    actor_id: UUID | None,
    action: str,
    resource_type: str,
    resource_id: UUID | None,
    metadata: dict[str, Any] | None = None,
    request_id: str | None = None,
) -> AuditLog:
    audit_log = AuditLog(
        actor_id=actor_id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        metadata_=metadata or {},
        request_id=request_id,
    )

    db.add(audit_log)
    db.flush()
    db.refresh(audit_log)

    return audit_log

def get_audit_logs(
    db: Session,
    actor_id: UUID | None = None,
    action: str | None = None,
    resource_type: str | None = None,
    resource_id: UUID | None = None,
    request_id: str | None = None,
    created_after: datetime | None = None,
    created_before: datetime | None = None,
    limit: int = 100,
    offset: int = 0,
) -> list[AuditLog]:
    statement = select(AuditLog)

    if actor_id is not None:
        statement = statement.where(AuditLog.actor_id == actor_id)

    if action is not None:
        statement = statement.where(AuditLog.action == action)

    if resource_type is not None:
        statement = statement.where(
            AuditLog.resource_type == resource_type
        )

    if resource_id is not None:
        statement = statement.where(AuditLog.resource_id == resource_id)

    if request_id is not None:
        statement = statement.where(AuditLog.request_id == request_id)

    if created_after is not None:
        statement = statement.where(
            AuditLog.created_at >= created_after
        )

    if created_before is not None:
        statement = statement.where(
            AuditLog.created_at <= created_before
        )
    statement = (
        statement
        .order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
        .limit(limit)
        .offset(offset)
    )

    return list(db.scalars(statement).all())

def get_audit_log_by_id(
    db: Session,
    audit_id: UUID,
) -> AuditLog | None:
    statement = select(AuditLog).where(
        AuditLog.id == audit_id,
    )

    return db.scalar(statement)