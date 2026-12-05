"""Password hashing and token primitives. Pure functions: no database, no settings."""

import hashlib
import secrets
from datetime import datetime, timedelta

import jwt
from pwdlib import PasswordHash

JWT_ALGORITHM = "HS256"
# Upper bound for passwords: registration validates it, login rejects longer input before hashing.
PASSWORD_MAX_LENGTH = 128

password_hash = PasswordHash.recommended()

# Verified against when the e-mail is unknown, so the response time doesn't reveal whether
# an account exists.
DUMMY_HASH = password_hash.hash("dummy-password")


def hash_password(password: str) -> str:
    return password_hash.hash(password)


def verify_password(password: str, hashed_password: str) -> bool:
    return password_hash.verify(password, hashed_password)


def create_access_token(
    user_id: int, *, secret: str, expires_delta: timedelta, now: datetime
) -> str:
    payload = {"sub": str(user_id), "exp": now + expires_delta}
    return jwt.encode(payload, secret, algorithm=JWT_ALGORITHM)


def decode_access_token(token: str, *, secret: str) -> int:
    """Returns the user id; raises `jwt.InvalidTokenError` for any invalid token."""
    payload = jwt.decode(
        token, secret, algorithms=[JWT_ALGORITHM], options={"require": ["exp", "sub"]}
    )
    try:
        return int(payload["sub"])
    except ValueError as error:
        raise jwt.InvalidTokenError("Subject is not a user id") from error


def new_refresh_token() -> str:
    return secrets.token_urlsafe(32)


def hash_refresh_token(token: str) -> str:
    # SHA-256 is enough: the token carries 256 bits of randomness, so a slow hash adds nothing.
    return hashlib.sha256(token.encode()).hexdigest()
