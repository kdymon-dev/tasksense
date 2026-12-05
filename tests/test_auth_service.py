from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import service
from app.auth.models import AuthSession, RefreshToken, User
from app.auth.security import PASSWORD_MAX_LENGTH, hash_refresh_token
from app.core.config import settings

NOW = datetime(2026, 12, 4, 12, 0, tzinfo=UTC)


def token_row(session: Session, raw_token: str) -> RefreshToken:
    return session.scalars(
        select(RefreshToken).where(RefreshToken.token_hash == hash_refresh_token(raw_token))
    ).one()


def test_register_race_on_unique_email_raises_email_taken(
    session: Session, user: User, monkeypatch: pytest.MonkeyPatch
) -> None:
    # A concurrent registration: the pre-check sees no user, the INSERT hits the constraint.
    monkeypatch.setattr(service, "get_user_by_email", lambda *_args: None)

    with pytest.raises(service.EmailTakenError):
        service.register_user(session, user.email, "long-enough")


def test_rotation_returns_new_token_and_marks_old_one_used(session: Session, user: User) -> None:
    old_token = service.start_session(session, user, NOW)

    user_id, new_token = service.rotate_refresh_token(session, old_token, NOW)

    assert user_id == user.id
    assert new_token != old_token
    assert token_row(session, old_token).used_at == NOW


def test_reusing_used_token_revokes_session(session: Session, user: User) -> None:
    old_token = service.start_session(session, user, NOW)
    _, new_token = service.rotate_refresh_token(session, old_token, NOW)

    with pytest.raises(service.InvalidRefreshTokenError):
        service.rotate_refresh_token(session, old_token, NOW)

    with pytest.raises(service.InvalidRefreshTokenError):
        service.rotate_refresh_token(session, new_token, NOW)
    assert session.get_one(AuthSession, token_row(session, new_token).session_id).revoked_at == NOW


def test_expired_token_is_rejected_without_revoking_session(session: Session, user: User) -> None:
    token = service.start_session(session, user, NOW)
    after_expiry = NOW + timedelta(days=settings.refresh_token_expire_days, seconds=1)

    with pytest.raises(service.InvalidRefreshTokenError):
        service.rotate_refresh_token(session, token, after_expiry)

    assert session.get_one(AuthSession, token_row(session, token).session_id).revoked_at is None


def test_refreshing_never_extends_session_beyond_max_age(session: Session, user: User) -> None:
    token = service.start_session(session, user, NOW)
    refresh_every = timedelta(days=settings.refresh_token_expire_days - 1)

    moment = NOW
    while moment + refresh_every < NOW + timedelta(days=settings.session_max_age_days):
        moment += refresh_every
        _, token = service.rotate_refresh_token(session, token, moment)

    assert token_row(session, token).expires_at == NOW + timedelta(
        days=settings.session_max_age_days
    )


def test_overlong_password_is_rejected_without_hashing(
    session: Session, user: User, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail_if_hashing(*_args: object) -> bool:
        raise AssertionError("Argon2 must not run for an overlong password")

    monkeypatch.setattr(service, "verify_password", fail_if_hashing)

    authenticated = service.authenticate_user(session, user.email, "x" * (PASSWORD_MAX_LENGTH + 1))

    assert authenticated is None
