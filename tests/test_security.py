from datetime import UTC, datetime, timedelta

import jwt
import pytest

from app.auth.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    hash_refresh_token,
    verify_password,
)

SECRET = "unit-test-secret-key-at-least-32-chars"
NOW = datetime(2026, 12, 4, 12, 0, tzinfo=UTC)


def test_verify_password_accepts_only_the_hashed_password() -> None:
    hashed = hash_password("correct horse")

    assert verify_password("correct horse", hashed)
    assert not verify_password("wrong horse", hashed)


def test_access_token_round_trip() -> None:
    token = create_access_token(
        42, secret=SECRET, expires_delta=timedelta(minutes=15), now=datetime.now(UTC)
    )

    user_id = decode_access_token(token, secret=SECRET)

    assert user_id == 42


@pytest.mark.parametrize(
    "token",
    [
        pytest.param(
            create_access_token(1, secret=SECRET, expires_delta=timedelta(minutes=-1), now=NOW),
            id="expired",
        ),
        pytest.param(
            create_access_token(
                1,
                secret="another-secret-key-at-least-32-chars",
                expires_delta=timedelta(days=1),
                now=datetime.now(UTC),
            ),
            id="wrong signature",
        ),
        pytest.param(
            jwt.encode({"exp": datetime.now(UTC) + timedelta(days=1)}, SECRET, algorithm="HS256"),
            id="missing sub",
        ),
        pytest.param(
            jwt.encode(
                {"sub": "1", "exp": datetime.now(UTC) + timedelta(days=1)}, None, algorithm="none"
            ),
            id="alg none",
        ),
    ],
)
def test_decode_access_token_rejects_invalid_tokens(token: str) -> None:
    with pytest.raises(jwt.InvalidTokenError):
        decode_access_token(token, secret=SECRET)


def test_hash_refresh_token_is_deterministic_and_distinct() -> None:
    assert hash_refresh_token("a") == hash_refresh_token("a")
    assert hash_refresh_token("a") != hash_refresh_token("b")
