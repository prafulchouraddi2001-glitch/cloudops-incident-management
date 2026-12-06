
from typing import Any
from uuid import UUID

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
