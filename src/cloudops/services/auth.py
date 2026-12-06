
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session

from cloudops.core.config import get_settings
from cloudops.core.security import (
    create_access_token,
    create_refresh_token,
    hash_password,
    hash_refresh_token,
    verify_password,
)
from cloudops.models.user import User
from cloudops.repositories.auth import (
    create_refresh_token_session,
    create_user,
    get_refresh_token_session_by_hash,
    get_role_by_name,
    get_user_by_email,
        revoke_refresh_token_family,
)
from cloudops.repositories.auth import (
    update_user_profile as update_user_profile_record,
)
from cloudops.schemas.auth import UserProfileUpdate, UserRegister


class UserAlreadyExistsError(Exception):
    """Raised when an email address is already registered."""

class EmailAlreadyInUseError(Exception):
    """Raised when another account already uses the email address."""


class DefaultRoleNotConfiguredError(Exception):
    """Raised when the default VIEWER role is missing."""


class InvalidCredentialsError(Exception):
    """Raised when login credentials are invalid."""


class InvalidRefreshTokenError(Exception):
    """Raised when a refresh token is invalid or expired."""


class RefreshTokenReuseError(Exception):
    """Raised when an already-used refresh token is reused."""


def register_user(db: Session, user_data: UserRegister) -> User:
    existing_user = get_user_by_email(db, str(user_data.email))

    if existing_user is not None:
        raise UserAlreadyExistsError(
            "An account with this email address already exists."
        )
    class EmailAlreadyInUseError(Exception):
        """Raised when another account already uses the email address."""

    viewer_role = get_role_by_name(db, "VIEWER")

    if viewer_role is None:
        raise DefaultRoleNotConfiguredError(
            "The default VIEWER role has not been configured."
        )

    password_hash = hash_password(user_data.password)

    return create_user(
        db=db,
        email=str(user_data.email),
        full_name=user_data.full_name.strip(),
        password_hash=password_hash,
        role=viewer_role,
    )


def login_user(
    db: Session,
    email: str,
    password: str,
) -> dict[str, str | int]:
    user = get_user_by_email(db, email)

    if user is None or not verify_password(password, user.password_hash):
        raise InvalidCredentialsError("Invalid email or password.")

    if not user.is_active:
        raise InvalidCredentialsError("Invalid email or password.")

    settings = get_settings()

    refresh_token = create_refresh_token()
    token_family_id = uuid.uuid4()

    expires_at = datetime.now(UTC) + timedelta(
        days=settings.refresh_token_expire_days
    )

    create_refresh_token_session(
        db=db,
        user_id=user.id,
        token_hash=hash_refresh_token(refresh_token),
        token_family_id=token_family_id,
        expires_at=expires_at,
    )

    access_token = create_access_token(subject=str(user.id))

    return {
        "access_token": access_token,
        "refresh_token": refresh_token,
        "token_type": "bearer",
        "expires_in": settings.access_token_expire_minutes * 60,
    }


def refresh_user_tokens(
    db: Session,
    refresh_token: str,
) -> dict[str, str | int]:
    now = datetime.now(UTC)

    token_session = get_refresh_token_session_by_hash(
        db,
        hash_refresh_token(refresh_token),
    )

    if token_session is None:
        raise InvalidRefreshTokenError("Invalid or expired refresh token.")

    if token_session.revoked_at is not None:
        revoke_refresh_token_family(
            db,
            token_session.token_family_id,
            now,
        )
        raise RefreshTokenReuseError(
            "Refresh-token reuse detected. Session family revoked."
        )

    if token_session.expires_at <= now:
        raise InvalidRefreshTokenError("Invalid or expired refresh token.")

    user = db.get(User, token_session.user_id)

    if user is None or not user.is_active:
        revoke_refresh_token_family(
            db,
            token_session.token_family_id,
            now,
        )
        raise InvalidRefreshTokenError("Invalid or expired refresh token.")

    settings = get_settings()

    new_refresh_token = create_refresh_token()

    new_session = create_refresh_token_session(
        db=db,
        user_id=user.id,
        token_hash=hash_refresh_token(new_refresh_token),
        token_family_id=token_session.token_family_id,
        expires_at=now + timedelta(
            days=settings.refresh_token_expire_days
        ),
    )

    token_session.revoked_at = now
    token_session.replaced_by_id = new_session.id

    access_token = create_access_token(subject=str(user.id))

    return {
        "access_token": access_token,
        "refresh_token": new_refresh_token,
        "token_type": "bearer",
        "expires_in": settings.access_token_expire_minutes * 60,
    }


def logout_user_session(
    db: Session,
    refresh_token: str,
) -> None:
    now = datetime.now(UTC)

    token_session = get_refresh_token_session_by_hash(
        db,
        hash_refresh_token(refresh_token),
    )

    if token_session is None:
        return

    revoke_refresh_token_family(
        db,
        token_session.token_family_id,
        now,
    )

def update_user_profile(
    db: Session,
    user: User,
    user_data: UserProfileUpdate,
) -> User:
    updates = user_data.model_dump(exclude_unset=True)

    if "email" in updates:
        email = str(updates["email"])
        existing_user = get_user_by_email(db, email)

        if existing_user is not None and existing_user.id != user.id:
            raise EmailAlreadyInUseError(
                "An account with this email address already exists."
            )

        updates["email"] = email

    return update_user_profile_record(
        db=db,
        user=user,
        updates=updates,
    )