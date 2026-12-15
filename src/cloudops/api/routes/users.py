from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from cloudops.api.dependencies.auth import require_roles
from cloudops.core.database import get_db
from cloudops.models.user import User
from cloudops.schemas.users import (
    AdminUserListResponse,
    AdminUserResponse,
    AdminUserUpdate,
    UserRolesUpdate,
    UserStatusUpdate,
)
from cloudops.services.user import (
    AdminRoleNotConfiguredError,
    EmailAlreadyInUseError,
    InvalidUserRolesError,
    LastActiveAdminError,
    UserNotFoundError,
    get_admin_user,
    list_admin_users,
    update_admin_user,
    update_admin_user_roles,
    update_admin_user_status,
)

router = APIRouter(
    prefix="/users",
    tags=["Users"],
)


@router.get("", response_model=AdminUserListResponse)
def list_users_endpoint(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    is_active: bool | None = None,
    search: str | None = None,
    current_user: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
) -> AdminUserListResponse:
    try:
        users = list_admin_users(
            db=db,
            actor_id=current_user.id,
            limit=limit,
            offset=offset,
            is_active=is_active,
            search=search,
        )
        db.commit()
        return users
    except Exception:
        db.rollback()
        raise


@router.get("/{user_id}", response_model=AdminUserResponse)
def get_user_endpoint(
    user_id: UUID,
    current_user: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
) -> AdminUserResponse:
    try:
        user = get_admin_user(
            db=db,
            user_id=user_id,
            actor_id=current_user.id,
        )
        db.commit()
        return user
    except UserNotFoundError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found.",
        ) from None
    except Exception:
        db.rollback()
        raise


@router.patch("/{user_id}", response_model=AdminUserResponse)
def update_user_endpoint(
    user_id: UUID,
    user_data: AdminUserUpdate,
    current_user: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
) -> AdminUserResponse:
    try:
        user = update_admin_user(
            db=db,
            user_id=user_id,
            actor_id=current_user.id,
            user_data=user_data,
        )
        db.commit()
        return user
    except UserNotFoundError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found.",
        ) from None
    except EmailAlreadyInUseError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email address already exists.",
        ) from None
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The user update conflicts with an existing record.",
        ) from None
    except Exception:
        db.rollback()
        raise


@router.patch("/{user_id}/status", response_model=AdminUserResponse)
def update_user_status_endpoint(
    user_id: UUID,
    status_data: UserStatusUpdate,
    current_user: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
) -> AdminUserResponse:
    try:
        user = update_admin_user_status(
            db=db,
            user_id=user_id,
            actor_id=current_user.id,
            status_data=status_data,
        )
        db.commit()
        return user
    except UserNotFoundError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found.",
        ) from None
    except AdminRoleNotConfiguredError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="The ADMIN role is not configured.",
        ) from None
    except LastActiveAdminError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The last active administrator cannot be deactivated.",
        ) from None
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The user status update conflicts with an existing record.",
        ) from None
    except Exception:
        db.rollback()
        raise


@router.put("/{user_id}/roles", response_model=AdminUserResponse)
def update_user_roles_endpoint(
    user_id: UUID,
    roles_data: UserRolesUpdate,
    current_user: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
) -> AdminUserResponse:
    try:
        user = update_admin_user_roles(
            db=db,
            user_id=user_id,
            actor_id=current_user.id,
            roles_data=roles_data,
        )
        db.commit()
        return user
    except UserNotFoundError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found.",
        ) from None
    except AdminRoleNotConfiguredError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="The ADMIN role is not configured.",
        ) from None
    except InvalidUserRolesError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from None
    except LastActiveAdminError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from None
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The user role update conflicts with an existing record.",
        ) from None
    except Exception:
        db.rollback()
        raise
