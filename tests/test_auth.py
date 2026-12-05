from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.models import User
from tests.conftest import USER_PASSWORD, bearer_headers


def login(client: TestClient, email: str, password: str = USER_PASSWORD) -> dict[str, str]:
    response = client.post("/auth/token", data={"username": email, "password": password})
    assert response.status_code == 200
    body: dict[str, str] = response.json()
    return body


def test_registers_user_without_exposing_password(
    anonymous_client: TestClient, session: Session
) -> None:
    response = anonymous_client.post(
        "/auth/register", json={"email": " New.User@Example.com", "password": "long-enough"}
    )

    assert response.status_code == 201
    body = response.json()
    assert body["email"] == "new.user@example.com"
    assert "password" not in body
    assert "hashed_password" not in body
    assert session.scalar(select(User).where(User.email == "new.user@example.com")) is not None


def test_rejects_taken_email_regardless_of_case(anonymous_client: TestClient, user: User) -> None:
    response = anonymous_client.post(
        "/auth/register", json={"email": "OWNER@example.com", "password": "long-enough"}
    )

    assert response.status_code == 409


def test_rejects_short_password(anonymous_client: TestClient) -> None:
    response = anonymous_client.post(
        "/auth/register", json={"email": "short@example.com", "password": "short"}
    )

    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", "password"]


def test_login_returns_access_token_for_me(anonymous_client: TestClient, user: User) -> None:
    tokens = login(anonymous_client, "Owner@Example.com")

    response = anonymous_client.get(
        "/auth/me", headers={"Authorization": f"Bearer {tokens['access_token']}"}
    )

    assert tokens["token_type"] == "bearer"
    assert response.status_code == 200
    assert response.json()["id"] == user.id


def test_login_rejects_wrong_password_and_unknown_email(
    anonymous_client: TestClient, user: User
) -> None:
    wrong_password = anonymous_client.post(
        "/auth/token", data={"username": user.email, "password": "wrong-password"}
    )
    unknown_email = anonymous_client.post(
        "/auth/token", data={"username": "nobody@example.com", "password": USER_PASSWORD}
    )

    assert wrong_password.status_code == 401
    assert unknown_email.status_code == 401
    assert wrong_password.json() == unknown_email.json()
    assert wrong_password.headers["WWW-Authenticate"] == "Bearer"


def test_me_rejects_missing_and_invalid_token(
    anonymous_client: TestClient, session: Session, other_user: User
) -> None:
    deleted_user_headers = bearer_headers(other_user)
    session.delete(other_user)
    session.commit()

    missing = anonymous_client.get("/auth/me")
    invalid = anonymous_client.get("/auth/me", headers={"Authorization": "Bearer not-a-jwt"})
    deleted_user = anonymous_client.get("/auth/me", headers=deleted_user_headers)

    assert missing.status_code == 401
    assert invalid.status_code == 401
    assert invalid.headers["WWW-Authenticate"] == "Bearer"
    assert deleted_user.status_code == 401


def test_refresh_returns_new_working_pair(anonymous_client: TestClient, user: User) -> None:
    tokens = login(anonymous_client, user.email)

    response = anonymous_client.post(
        "/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
    )

    assert response.status_code == 200
    new_tokens = response.json()
    assert new_tokens["refresh_token"] != tokens["refresh_token"]
    me = anonymous_client.get(
        "/auth/me", headers={"Authorization": f"Bearer {new_tokens['access_token']}"}
    )
    assert me.status_code == 200


def test_logout_revokes_refresh_token(anonymous_client: TestClient, user: User) -> None:
    tokens = login(anonymous_client, user.email)

    logout = anonymous_client.post("/auth/logout", json={"refresh_token": tokens["refresh_token"]})
    refresh = anonymous_client.post(
        "/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
    )

    assert logout.status_code == 204
    assert refresh.status_code == 401


def test_login_is_rate_limited_per_ip(anonymous_client: TestClient, user: User) -> None:
    for _ in range(10):
        login(anonymous_client, user.email)

    response = anonymous_client.post(
        "/auth/token", data={"username": user.email, "password": USER_PASSWORD}
    )

    assert response.status_code == 429
    assert int(response.headers["Retry-After"]) > 0
