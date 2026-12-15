
import uuid
from datetime import datetime

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from cloudops.models.refresh_token_session import RefreshTokenSession
from cloudops.models.role import Role
from cloudops.models.user import User
from cloudops.models.user_role import UserRole


def get_user_by_email(db: Session, email: str) -> User | None:
    statement = select(User).where(
        func.lower(User.email) == email.lower()
    )
    return db.scalar(statement)


def get_role_by_name(db: Session, role_name: str) -> Role | None:
    statement = select(Role).where(
        Role.name == role_name
    )
    return db.scalar(statement)


def create_user(
    db: Session,
    email: str,
    full_name: str,
    password_hash: str,
    role: Role,
) -> User:
    user = User(
        email=email,
        full_name=full_name,
        password_hash=password_hash,
    )

    db.add(user)
    db.flush()

    user_role = UserRole(
        user_id=user.id,
        role_id=role.id,
    )

    db.add(user_role)
    db.flush()
    db.refresh(user)

    return user


def create_refresh_token_session(
    db: Session,
    user_id: uuid.UUID,
    token_hash: str,
    token_family_id: uuid.UUID,
    expires_at: datetime,
) -> RefreshTokenSession:
    session = RefreshTokenSession(
        user_id=user_id,
        token_hash=token_hash,
        token_family_id=token_family_id,
        expires_at=expires_at,
    )

    db.add(session)
    db.flush()

    return session


def get_refresh_token_session_by_hash_unlocked(
    db: Session,
    token_hash: str,
) -> RefreshTokenSession | None:
    statement = select(RefreshTokenSession).where(
        RefreshTokenSession.token_hash == token_hash
    )

    return db.scalar(statement)


def get_refresh_token_session_by_hash(
    db: Session,
    token_hash: str,
) -> RefreshTokenSession | None:
    statement = (
        select(RefreshTokenSession)
        .where(RefreshTokenSession.token_hash == token_hash)
        .with_for_update()
        .execution_options(populate_existing=True)
    )

    return db.scalar(statement)


def revoke_refresh_token_family(
    db: Session,
    token_family_id: uuid.UUID,
    revoked_at: datetime,
) -> None:
    statement = (
        update(RefreshTokenSession)
        .where(
            RefreshTokenSession.token_family_id == token_family_id,
            RefreshTokenSession.revoked_at.is_(None),
        )
        .values(revoked_at=revoked_at)
    )

    db.execute(statement)


def update_user_profile(
    db: Session,
    user: User,
    updates: dict[str, str],
) -> User:
    for field, value in updates.items():
        setattr(user, field, value)

    db.flush()
    db.refresh(user)

    return user
