from datetime import UTC, datetime, timedelta

import jwt
from fastapi.testclient import TestClient

from torre.models import User
from torre.settings import get_settings


def test_login_returns_bearer_token(client: TestClient, user: User, user_password: str) -> None:
    response = client.post(
        "/auth/token",
        data={"username": user.email, "password": user_password},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert isinstance(body["access_token"], str)


def test_login_with_wrong_password_returns_401(client: TestClient, user: User) -> None:
    response = client.post(
        "/auth/token",
        data={"username": user.email, "password": "senha-errada"},
    )

    assert response.status_code == 401


def test_login_with_unknown_email_returns_401(client: TestClient) -> None:
    response = client.post(
        "/auth/token",
        data={"username": "ninguem@torre.dev", "password": "qualquer-senha"},
    )

    assert response.status_code == 401


def test_me_returns_logged_user(
    client: TestClient, user: User, auth_headers: dict[str, str]
) -> None:
    response = client.get("/auth/me", headers=auth_headers)

    assert response.status_code == 200
    assert response.json()["email"] == user.email
    assert "password_hash" not in response.json()


def test_me_without_token_returns_401(client: TestClient) -> None:
    response = client.get("/auth/me")

    assert response.status_code == 401


def test_me_with_tampered_token_returns_401(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    tampered = {"Authorization": auth_headers["Authorization"] + "x"}

    response = client.get("/auth/me", headers=tampered)

    assert response.status_code == 401


def test_me_with_expired_token_returns_401(client: TestClient, user: User) -> None:
    settings = get_settings()
    expired = jwt.encode(
        {"sub": str(user.id), "exp": datetime.now(UTC) - timedelta(minutes=1)},
        settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
    )

    response = client.get("/auth/me", headers={"Authorization": f"Bearer {expired}"})

    assert response.status_code == 401
