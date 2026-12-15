"""Tipos de acesso: administrador faz tudo; somente leitura só consulta."""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

from torre import cli
from torre.models import Automation, User
from torre.schemas import UserRole
from torre.security import create_access_token, hash_password

VIEWER_PASSWORD = "senha-leitura-123"


@pytest.fixture
def viewer(session: Session) -> User:
    user = User(
        email="leitura@torre.dev",
        full_name="Pessoa Somente Leitura",
        password_hash=hash_password(VIEWER_PASSWORD),
        role=UserRole.VIEWER.value,
    )
    session.add(user)
    session.commit()
    return user


@pytest.fixture
def viewer_headers(viewer: User) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token(str(viewer.id))}"}


@pytest.fixture
def automation(session: Session) -> Automation:
    item = Automation(name="robo-ficticio", platform="python", heartbeat_interval_min=60)
    session.add(item)
    session.commit()
    return item


# --- API ---


def test_existing_users_are_admins(client: TestClient, auth_headers: dict[str, str]) -> None:
    response = client.get("/auth/me", headers=auth_headers)

    assert response.json()["role"] == "admin"


def test_me_shows_viewer_role(client: TestClient, viewer_headers: dict[str, str]) -> None:
    response = client.get("/auth/me", headers=viewer_headers)

    assert response.json()["role"] == "viewer"


@pytest.mark.parametrize(
    "path",
    ["/automations", "/automations/{id}", "/automations/{id}/runs"],
    ids=["lista", "detalhe", "execucoes"],
)
def test_viewer_can_read(
    client: TestClient, viewer_headers: dict[str, str], automation: Automation, path: str
) -> None:
    response = client.get(path.format(id=automation.id), headers=viewer_headers)

    assert response.status_code == 200


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        (
            "POST",
            "/automations",
            {"name": "nova", "platform": "python", "heartbeat_interval_min": 60},
        ),
        ("PATCH", "/automations/{id}", {"active": False}),
        ("DELETE", "/automations/{id}", None),
        ("POST", "/automations/{id}/api-keys", {"name": "vm-agendador"}),
        ("GET", "/automations/{id}/api-keys", None),
    ],
    ids=["cadastrar", "alterar", "excluir", "gerar-chave", "listar-chaves"],
)
def test_viewer_cannot_change_anything(
    client: TestClient,
    session: Session,
    viewer_headers: dict[str, str],
    automation: Automation,
    method: str,
    path: str,
    body: dict[str, object] | None,
) -> None:
    response = client.request(
        method, path.format(id=automation.id), headers=viewer_headers, json=body
    )

    assert response.status_code == 403
    session.refresh(automation)
    assert automation.active is True  # nada mudou


def test_viewer_cannot_revoke_a_key(
    client: TestClient,
    auth_headers: dict[str, str],
    viewer_headers: dict[str, str],
    automation: Automation,
) -> None:
    created = client.post(
        f"/automations/{automation.id}/api-keys", headers=auth_headers, json={"name": "chave"}
    ).json()

    response = client.post(f"/api-keys/{created['id']}/revoke", headers=viewer_headers)

    assert response.status_code == 403


def test_admin_still_changes(
    client: TestClient, auth_headers: dict[str, str], automation: Automation
) -> None:
    response = client.patch(
        f"/automations/{automation.id}", headers=auth_headers, json={"active": False}
    )

    assert response.status_code == 200


# --- Painel ---


def _login(client: TestClient, email: str, password: str) -> None:
    client.post("/login", data={"email": email, "senha": password})


def test_viewer_panel_shows_no_controls(
    client: TestClient, viewer: User, automation: Automation
) -> None:
    _login(client, viewer.email, VIEWER_PASSWORD)

    page = client.get(f"/painel/automacoes/{automation.id}")

    assert page.status_code == 200
    assert "somente leitura" in page.text
    assert "Salvar alterações" not in page.text
    assert "Chaves de API" not in page.text
    assert "Últimas execuções" in page.text


def test_admin_panel_keeps_controls(
    client: TestClient, user: User, user_password: str, automation: Automation
) -> None:
    _login(client, user.email, user_password)

    page = client.get(f"/painel/automacoes/{automation.id}")

    assert "Salvar alterações" in page.text
    assert "Chaves de API" in page.text
    assert "somente leitura" not in page.text


@pytest.mark.parametrize(
    ("path", "data"),
    [
        ("/painel/automacoes/{id}/editar", {"intervalo": "30", "dias": ["0"], "minutos": "0"}),
        ("/painel/automacoes/{id}/chaves", {"nome": "vm-agendador"}),
        ("/painel/automacoes/{id}/chaves/1/revogar", {}),
    ],
    ids=["editar", "gerar-chave", "revogar-chave"],
)
def test_viewer_panel_posts_are_refused(
    client: TestClient,
    session: Session,
    viewer: User,
    automation: Automation,
    path: str,
    data: dict[str, object],
) -> None:
    _login(client, viewer.email, VIEWER_PASSWORD)

    response = client.post(path.format(id=automation.id), data=data)

    assert response.status_code == 403
    session.refresh(automation)
    assert automation.heartbeat_interval_min == 60  # nada mudou


# --- Linha de comando ---


@pytest.fixture
def typed(monkeypatch: pytest.MonkeyPatch, engine: Engine) -> Iterator[list[str]]:
    """Respostas que a pessoa "digita", na ordem em que o comando pergunta."""
    answers: list[str] = []
    monkeypatch.setattr(cli, "SessionLocal", sessionmaker(bind=engine, expire_on_commit=False))
    monkeypatch.setattr("builtins.input", lambda _prompt="": answers.pop(0))
    monkeypatch.setattr("getpass.getpass", lambda _prompt="": answers.pop(0))
    yield answers


@pytest.mark.parametrize(
    ("answer", "expected"),
    [("", "admin"), ("1", "admin"), ("2", "viewer")],
    ids=["enter-e-admin", "admin", "leitura"],
)
def test_create_user_asks_the_role(
    typed: list[str],
    session: Session,
    capsys: pytest.CaptureFixture[str],
    answer: str,
    expected: str,
) -> None:
    typed += ["nova@torre.dev", "Pessoa Nova", "senha-nova-456", answer]

    cli.create_user()

    created = session.query(User).filter_by(email="nova@torre.dev").one()
    assert created.role == expected
    assert "Usuário criado" in capsys.readouterr().out


def test_create_user_rejects_unknown_role(typed: list[str], session: Session) -> None:
    typed += ["nova@torre.dev", "Pessoa Nova", "senha-nova-456", "3"]

    with pytest.raises(SystemExit):
        cli.create_user()

    assert session.query(User).filter_by(email="nova@torre.dev").first() is None


def test_set_role_changes_an_existing_user(
    typed: list[str], user: User, session: Session, capsys: pytest.CaptureFixture[str]
) -> None:
    typed += [user.email, "2"]

    cli.set_role()

    session.refresh(user)
    assert user.role == "viewer"
    assert "somente leitura" in capsys.readouterr().out


def test_set_role_unknown_email(typed: list[str], capsys: pytest.CaptureFixture[str]) -> None:
    typed += ["ninguem@torre.dev", "1"]

    with pytest.raises(SystemExit):
        cli.set_role()

    assert "Nada foi alterado" in capsys.readouterr().out
