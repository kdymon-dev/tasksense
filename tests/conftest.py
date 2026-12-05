import os
from collections.abc import Iterator
from datetime import UTC, datetime

# Must be set before the app (and its Settings) is imported; real env vars still win.
os.environ.setdefault("JWT_SECRET_KEY", "test-secret-key-at-least-32-characters-long")
# Tests run without Redis.
os.environ["RATE_LIMIT_STORAGE_URI"] = "memory://"

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session

from app import models  # noqa: F401  (registers models on Base.metadata)
from app.auth.models import User
from app.auth.security import hash_password
from app.auth.service import issue_access_token
from app.core.database import Base, get_session
from app.core.rate_limit import limiter
from app.main import app

# Separate database from the dev one in compose.yaml, so tests never wipe dev data.
TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+psycopg://tasksense:tasksense@localhost:5434/tasksense_test",
)


@pytest.fixture(scope="session")
def engine() -> Iterator[Engine]:
    """Schema created once per test run from the models."""
    test_engine = create_engine(TEST_DATABASE_URL)
    Base.metadata.drop_all(test_engine)
    Base.metadata.create_all(test_engine)
    yield test_engine
    test_engine.dispose()


@pytest.fixture
def session(engine: Engine) -> Iterator[Session]:
    """Each test runs in a transaction rolled back afterwards (like DatabaseTransactions).

    `session.commit()` in the code under test only releases a savepoint.
    """
    with (
        engine.connect() as connection,
        connection.begin() as transaction,
        Session(
            bind=connection, expire_on_commit=False, join_transaction_mode="create_savepoint"
        ) as db_session,
    ):
        yield db_session
        transaction.rollback()


USER_PASSWORD = "correct-horse-battery"
# Hashed once per run: Argon2 takes ~0.1 s, and most tests need a user.
USER_PASSWORD_HASH = hash_password(USER_PASSWORD)


def make_user(session: Session, email: str) -> User:
    user = User(email=email, hashed_password=USER_PASSWORD_HASH)
    session.add(user)
    session.commit()
    return user


def bearer_headers(user: User) -> dict[str, str]:
    token = issue_access_token(user.id, datetime.now(UTC))
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def user(session: Session) -> User:
    return make_user(session, "owner@example.com")


@pytest.fixture
def other_user(session: Session) -> User:
    return make_user(session, "stranger@example.com")


@pytest.fixture
def anonymous_client(session: Session) -> Iterator[TestClient]:
    """HTTP client using the test DB session (like $this->app->instance() in Laravel)."""
    app.dependency_overrides[get_session] = lambda: session
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def client(session: Session, user: User) -> Iterator[TestClient]:
    """HTTP client logged in as `user`."""
    app.dependency_overrides[get_session] = lambda: session
    with TestClient(app, headers=bearer_headers(user)) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture(autouse=True)
def reset_rate_limits() -> None:
    """Limits are keyed by client IP, and every test client shares one."""
    limiter.reset()
