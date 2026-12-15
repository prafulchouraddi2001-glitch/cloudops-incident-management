from collections.abc import Callable
from uuid import UUID

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from cloudops.core.database import get_db
from cloudops.core.security import decode_access_token
from cloudops.models.role import Role
from cloudops.models.user import User
from cloudops.models.user_role import UserRole
from cloudops.repositories.audit import create_audit_log

bearer_scheme = HTTPBearer(auto_error=False)


def get_bearer_token(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> str:
    if credentials is None:
        create_audit_log(
            db=db,
            actor_id=None,
            action="AUTHENTICATION_TOKEN_REJECTED",
            resource_type="USER",
            resource_id=None,
            metadata={"reason": "MISSING_OR_INVALID_BEARER_CREDENTIALS"},
        )
        db.commit()

        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return credentials.credentials


def get_current_user(
    token: str = Depends(get_bearer_token),
    db: Session = Depends(get_db),
) -> User:
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired authentication credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )

    try:
        payload = decode_access_token(token)
        subject = payload.get("sub")

        if not isinstance(subject, str):
            raise jwt.InvalidTokenError("Invalid subject claim")

        user_id = UUID(subject)

    except (jwt.InvalidTokenError, ValueError):
        create_audit_log(
            db=db,
            actor_id=None,
            action="AUTHENTICATION_TOKEN_REJECTED",
            resource_type="USER",
            resource_id=None,
            metadata={"reason": "INVALID_OR_EXPIRED_TOKEN"},
        )
        db.commit()

        raise credentials_exception from None

    statement = select(User).where(
        User.id == user_id,
        User.is_active.is_(True),
    )

    user = db.scalar(statement)

    if user is None:
        create_audit_log(
            db=db,
            actor_id=None,
            action="AUTHENTICATION_TOKEN_REJECTED",
            resource_type="USER",
            resource_id=user_id,
            metadata={"reason": "USER_NOT_FOUND_OR_INACTIVE"},
        )
        db.commit()

        raise credentials_exception

    return user


def require_roles(*allowed_roles: str) -> Callable:
    def role_checker(
        current_user: User = Depends(get_current_user),
        db: Session = Depends(get_db),
    ) -> User:
        statement = (
            select(Role.name)
            .join(UserRole, UserRole.role_id == Role.id)
            .where(UserRole.user_id == current_user.id)
        )

        user_roles = set(db.scalars(statement).all())

        if not user_roles.intersection(allowed_roles):
            create_audit_log(
                db=db,
                actor_id=current_user.id,
                action="AUTHORIZATION_FAILED",
                resource_type="USER",
                resource_id=current_user.id,
                metadata={
                    "user_roles": sorted(user_roles),
                    "required_roles": sorted(allowed_roles),
                },
            )
            db.commit()

            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions",
            )

        return current_user

    return role_checker
