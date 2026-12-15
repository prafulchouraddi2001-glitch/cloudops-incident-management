from datetime import datetime
from uuid import UUID

from sqlalchemy.orm import Session

from cloudops.models.audit_log import AuditLog
from cloudops.repositories.audit import (
    create_audit_log,
    get_audit_log_by_id,
    get_audit_logs,
)


class AuditLogNotFoundError(Exception):
    """Raised when an audit log cannot be found."""


def list_audit_logs(
    db: Session,
    actor_id: UUID,
    actor_filter: UUID | None = None,
    action: str | None = None,
    resource_type: str | None = None,
    created_after: datetime | None = None,
    created_before: datetime | None = None,
    limit: int = 100,
    offset: int = 0,
) -> list[AuditLog]:
    audit_logs = get_audit_logs(
        db=db,
        actor_id=actor_filter,
        action=action,
        resource_type=resource_type,
        created_after=created_after,
        created_before=created_before,
        limit=limit,
        offset=offset,
    )

    create_audit_log(
        db=db,
        actor_id=actor_id,
        action="AUDIT_LOGS_VIEWED",
        resource_type="AUDIT_LOG",
        resource_id=None,
        metadata={"result_count": len(audit_logs)},
    )

    return audit_logs


def retrieve_audit_log(
    db: Session,
    audit_id: UUID,
    actor_id: UUID,
) -> AuditLog:
    audit_log = get_audit_log_by_id(db, audit_id)

    create_audit_log(
        db=db,
        actor_id=actor_id,
        action="AUDIT_LOG_VIEWED",
        resource_type="AUDIT_LOG",
        resource_id=audit_id,
        metadata={"found": audit_log is not None},
    )

    if audit_log is None:
        raise AuditLogNotFoundError(
            f"Audit log '{audit_id}' was not found."
        )

    return audit_log
