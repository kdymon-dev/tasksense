from datetime import datetime, timedelta

from psycopg.errors import UniqueViolation
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth.models import AuthSession, RefreshToken, User
from app.auth.security import (
    DUMMY_HASH,
    PASSWORD_MAX_LENGTH,
    create_access_token,
    decode_access_token,
    hash_password,
    hash_refresh_token,
    new_refresh_token,
    verify_password,
)
from app.core.config import settings


class EmailTakenError(Exception):
    def __init__(self, email: str) -> None:
        super().__init__(f"E-mail {email} is already registered")
        self.email = email


def normalize_email(email: str) -> str:
    return email.strip().lower()


def get_user_by_email(session: Session, email: str) -> User | None:
    return session.scalar(select(User).where(User.email == normalize_email(email)))


def register_user(session: Session, email: str, password: str) -> User:
    email = normalize_email(email)
    if get_user_by_email(session, email) is not None:
        raise EmailTakenError(email)
    user = User(email=email, hashed_password=hash_password(password))
    session.add(user)
    try:
        session.commit()
    except IntegrityError as error:
        # A concurrent registration won the race after our SELECT.
        session.rollback()
        orig = error.orig
        if isinstance(orig, UniqueViolation) and orig.diag.constraint_name == "uq_users_email":
            raise EmailTakenError(email) from None
        raise
    return user


def authenticate_user(session: Session, email: str, password: str) -> User | None:
    if len(password) > PASSWORD_MAX_LENGTH:
        # Registration never accepts such a password; rejecting it early keeps huge inputs away
        # from Argon2.
        return None
    user = get_user_by_email(session, email)
    if user is None:
        # Same work as for a wrong password, so timing doesn't reveal whether the account exists.
        verify_password(password, DUMMY_HASH)
        return None
    if not verify_password(password, user.hashed_password):
        return None
    return user


def issue_access_token(user_id: int, now: datetime) -> str:
    return create_access_token(
        user_id,
        secret=settings.jwt_secret_key.get_secret_value(),
        expires_delta=timedelta(minutes=settings.access_token_expire_minutes),
        now=now,
    )


def user_id_from_access_token(token: str) -> int:
    """Raises `jwt.InvalidTokenError` for any invalid token."""
    return decode_access_token(token, secret=settings.jwt_secret_key.get_secret_value())


class InvalidRefreshTokenError(Exception):
    """Unknown, expired or already used refresh token, or a revoked session."""


def start_session(session: Session, user: User, now: datetime) -> str:
    """Creates a session with its first refresh token; returns the raw token (stored hashed)."""
    auth_session = AuthSession(user_id=user.id, created_at=now)
    session.add(auth_session)
    session.flush()
    raw_token = _issue_refresh_token(session, auth_session, now)
    session.commit()
    return raw_token


# Rotation and logout lock the session row (FOR UPDATE) before reading or changing its tokens, so
# they run one after the other per session. Revocation is one column on the session, not an UPDATE
# of every token, so a token issued by a concurrent rotation can't escape it. Each path takes only
# this one lock, so there is no lock order to keep; login only inserts new rows.
def rotate_refresh_token(session: Session, raw_token: str, now: datetime) -> tuple[int, str]:
    """Marks the token used and issues the next one in the same session; returns the user id.

    Reusing an already used token revokes the whole session: someone else may hold a copy.
    """
    found = _lock_session_of_token(session, raw_token)
    if found is None:
        raise InvalidRefreshTokenError
    auth_session, token = found
    if auth_session.revoked_at is not None:
        raise InvalidRefreshTokenError
    if token.used_at is not None:
        auth_session.revoked_at = now
        # Committed although the request fails: the revocation must survive.
        session.commit()
        raise InvalidRefreshTokenError
    if token.expires_at <= now:
        raise InvalidRefreshTokenError
    token.used_at = now
    new_token = _issue_refresh_token(session, auth_session, now)
    session.commit()
    return auth_session.user_id, new_token


def revoke_session(session: Session, raw_token: str, now: datetime) -> None:
    """Revokes the token's session; an unknown token or a revoked session is a no-op."""
    found = _lock_session_of_token(session, raw_token)
    if found is None:
        return
    auth_session, _token = found
    if auth_session.revoked_at is None:
        auth_session.revoked_at = now
        session.commit()


def _issue_refresh_token(session: Session, auth_session: AuthSession, now: datetime) -> str:
    raw_token = new_refresh_token()
    # Sliding window, capped by the session's absolute lifetime: after that, log in again.
    expires_at = min(
        now + timedelta(days=settings.refresh_token_expire_days),
        auth_session.created_at + timedelta(days=settings.session_max_age_days),
    )
    session.add(
        RefreshToken(
            session_id=auth_session.id,
            token_hash=hash_refresh_token(raw_token),
            expires_at=expires_at,
            created_at=now,
        )
    )
    return raw_token


def _lock_session_of_token(
    session: Session, raw_token: str
) -> tuple[AuthSession, RefreshToken] | None:
    auth_session = session.scalar(
        select(AuthSession)
        .join(RefreshToken, RefreshToken.session_id == AuthSession.id)
        .where(RefreshToken.token_hash == hash_refresh_token(raw_token))
        .with_for_update(of=AuthSession)
        .execution_options(populate_existing=True)
    )
    if auth_session is None:
        return None
    # A separate statement after the lock: a concurrent rotation may have used the token while we
    # waited. Selecting the token in the locking query would not do — PostgreSQL re-reads only the
    # locked row after a wait, so the joined token row could be stale.
    token = session.scalars(
        select(RefreshToken)
        .where(RefreshToken.token_hash == hash_refresh_token(raw_token))
        .execution_options(populate_existing=True)
    ).one()
    return auth_session, token
