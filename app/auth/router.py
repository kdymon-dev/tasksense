from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.security import OAuth2PasswordRequestForm

from app.auth import service
from app.auth.dependencies import CurrentUserDep
from app.auth.models import User
from app.auth.schemas import RefreshRequest, TokenPair, UserCreate, UserRead
from app.core.config import settings
from app.core.database import SessionDep
from app.core.rate_limit import limiter

router = APIRouter(prefix="/auth", tags=["auth"])

# Per client IP. Endpoints with a limit take `request` and `response`: slowapi reads the first
# and adds the X-RateLimit-* headers to the second.
REGISTER_LIMIT = "5/hour"
LOGIN_LIMIT = "10/minute;50/hour"
REFRESH_LIMIT = "30/minute"


def token_pair(user_id: int, refresh_token: str, now: datetime) -> TokenPair:
    return TokenPair(
        access_token=service.issue_access_token(user_id, now),
        expires_in=settings.access_token_expire_minutes * 60,
        refresh_token=refresh_token,
    )


@router.post("/register", response_model=UserRead, status_code=status.HTTP_201_CREATED)
@limiter.limit(REGISTER_LIMIT)
def register(
    request: Request, response: Response, payload: UserCreate, session: SessionDep
) -> User:
    try:
        return service.register_user(session, payload.email, payload.password)
    except service.EmailTakenError:
        raise HTTPException(status.HTTP_409_CONFLICT, "E-mail already registered") from None


@router.post("/token")
@limiter.limit(LOGIN_LIMIT)
def login(
    request: Request,
    response: Response,
    form: Annotated[OAuth2PasswordRequestForm, Depends()],
    session: SessionDep,
) -> TokenPair:
    user = service.authenticate_user(session, form.username, form.password)
    if user is None:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "Incorrect e-mail or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    now = datetime.now(UTC)
    return token_pair(user.id, service.start_session(session, user, now), now)


@router.post("/refresh")
@limiter.limit(REFRESH_LIMIT)
def refresh(
    request: Request, response: Response, payload: RefreshRequest, session: SessionDep
) -> TokenPair:
    now = datetime.now(UTC)
    try:
        user_id, refresh_token = service.rotate_refresh_token(session, payload.refresh_token, now)
    except service.InvalidRefreshTokenError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid refresh token") from None
    return token_pair(user_id, refresh_token, now)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(payload: RefreshRequest, session: SessionDep) -> None:
    service.revoke_session(session, payload.refresh_token, datetime.now(UTC))


@router.get("/me", response_model=UserRead)
def me(user: CurrentUserDep) -> User:
    return user
