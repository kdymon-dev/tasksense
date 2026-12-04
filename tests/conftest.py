import os
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session

from app import models  # noqa: F401  (registers models on Base.metadata)
from app.core.database import Base, get_session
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


@pytest.fixture
def client(session: Session) -> Iterator[TestClient]:
    """HTTP client using the test DB session (like $this->app->instance() in Laravel)."""
    app.dependency_overrides[get_session] = lambda: session
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
