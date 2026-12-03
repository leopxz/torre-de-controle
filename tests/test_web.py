from fastapi.testclient import TestClient

from torre.models import User


def _login(client: TestClient, user: User, password: str) -> None:
    response = client.post(
        "/login",
        data={"email": user.email, "senha": password},
        follow_redirects=False,
    )
    assert response.status_code == 303


def test_painel_without_session_redirects_to_login(client: TestClient) -> None:
    response = client.get("/painel", follow_redirects=False)

    assert response.status_code == 303
    assert response.headers["location"] == "/login"


def test_login_page_is_open(client: TestClient) -> None:
    response = client.get("/login")

    assert response.status_code == 200
    assert 'name="email"' in response.text


def test_login_with_wrong_password_shows_error(client: TestClient, user: User) -> None:
    response = client.post("/login", data={"email": user.email, "senha": "senha-errada"})

    assert response.status_code == 401
    assert "E-mail ou senha incorretos." in response.text


def test_login_sets_httponly_session_cookie(
    client: TestClient, user: User, user_password: str
) -> None:
    response = client.post(
        "/login",
        data={"email": user.email, "senha": user_password},
        follow_redirects=False,
    )

    assert response.status_code == 303
    assert response.headers["location"] == "/painel"
    cookie = response.headers["set-cookie"]
    assert "torre_sessao=" in cookie
    assert "HttpOnly" in cookie


def test_painel_with_session_shows_user(client: TestClient, user: User, user_password: str) -> None:
    _login(client, user, user_password)

    response = client.get("/painel")

    assert response.status_code == 200
    assert user.full_name in response.text


def test_status_without_session_asks_htmx_to_redirect(client: TestClient) -> None:
    response = client.get("/painel/status")

    assert response.headers["HX-Redirect"] == "/login"


def test_logout_ends_session(client: TestClient, user: User, user_password: str) -> None:
    _login(client, user, user_password)

    client.post("/logout", follow_redirects=False)
    response = client.get("/painel", follow_redirects=False)

    assert response.status_code == 303


def test_static_css_is_served(client: TestClient) -> None:
    response = client.get("/static/painel.css")

    assert response.status_code == 200
    assert "--fundo" in response.text
