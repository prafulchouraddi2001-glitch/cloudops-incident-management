
from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from cloudops.api.dependencies.auth import get_current_user
from cloudops.core.database import get_db
from cloudops.models.user import User
from cloudops.schemas.auth import (
    RefreshTokenRequest,
    TokenResponse,
    UserLogin,
    UserProfileUpdate,
    UserRegister,
    UserResponse,
)
from cloudops.services.auth import (
    DefaultRoleNotConfiguredError,
    EmailAlreadyInUseError,
    InvalidCredentialsError,
    InvalidRefreshTokenError,
    RefreshTokenReuseError,
    UserAlreadyExistsError,
    login_user,
    logout_user_session,
    refresh_user_tokens,
    register_user,
    update_user_profile,
)

router = APIRouter(
    prefix="/auth",
    tags=["Authentication"],
)


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
)
def register(
    user_data: UserRegister,
    db: Session = Depends(get_db),
) -> User:
    try:
        user = register_user(db, user_data)
        db.commit()
        db.refresh(user)

        return user

    except UserAlreadyExistsError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email address already exists.",
        ) from None

    except DefaultRoleNotConfiguredError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="User registration is temporarily unavailable.",
        ) from None

    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The account could not be created because of a data conflict.",
        ) from None


@router.post(
    "/login",
    response_model=TokenResponse,
)
def login(
    user_data: UserLogin,
    db: Session = Depends(get_db),
) -> TokenResponse:
    try:
        tokens = login_user(
            db=db,
            email=str(user_data.email),
            password=user_data.password,
        )

        db.commit()

        return TokenResponse(**tokens)

    except InvalidCredentialsError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from None

    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to complete login.",
        ) from None


@router.post(
    "/refresh",
    response_model=TokenResponse,
)
def refresh(
    token_data: RefreshTokenRequest,
    db: Session = Depends(get_db),
) -> TokenResponse:
    try:
        tokens = refresh_user_tokens(
            db=db,
            refresh_token=token_data.refresh_token,
        )

        db.commit()

        return TokenResponse(**tokens)

    except RefreshTokenReuseError:
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token reuse detected. Please log in again.",
        ) from None

    except InvalidRefreshTokenError:
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired refresh token.",
        ) from None

    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to refresh authentication tokens.",
        ) from None


@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
)
def logout(
    token_data: RefreshTokenRequest,
    db: Session = Depends(get_db),
) -> Response:
    try:
        logout_user_session(
            db=db,
            refresh_token=token_data.refresh_token,
        )

        db.commit()

        return Response(status_code=status.HTTP_204_NO_CONTENT)

    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to complete logout.",
        ) from None

@router.get(
    "/me",
    response_model=UserResponse,
)
def get_me(
    current_user: User = Depends(get_current_user),
) -> User:
    return current_user

@router.patch(
    "/me",
    response_model=UserResponse,
)
def update_me(
    user_data: UserProfileUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> User:
    try:
        user = update_user_profile(
            db=db,
            user=current_user,
            user_data=user_data,
        )

        db.commit()
        db.refresh(user)

        return user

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
            detail="The account could not be updated because of a data conflict.",
        ) from None