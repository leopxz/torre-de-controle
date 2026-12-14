import re
from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from torre.models import ApiKey, Automation, Run, User
from torre.schemas import RunStatus


def _login(client: TestClient, user: User, password: str) -> None:
    response = client.post(
        "/login",
        data={"email": user.email, "senha": password},
        follow_redirects=False,
    )
    assert response.status_code == 303


def _create_automation(
    session: Session, name: str = "robo-painel-teste", minutes_saved: int = 0
) -> Automation:
    automation = Automation(
        name=name,
        platform="python",
        heartbeat_interval_min=60,
        minutes_saved_per_run=minutes_saved,
    )
    session.add(automation)
    session.commit()
    return automation


def _generate_key(client: TestClient, automation_id: int, nome: str = "chave-teste") -> str:
    """Gera uma chave pela tela e devolve a chave crua, que aparece uma única vez."""
    response = client.post(f"/painel/automacoes/{automation_id}/chaves", data={"nome": nome})
    assert response.status_code == 200
    match = re.search(r'id="nova-chave">([^<]+)<', response.text)
    assert match is not None
    return match.group(1)


# --- Login e sessão ---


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


def test_logout_ends_session(client: TestClient, user: User, user_password: str) -> None:
    _login(client, user, user_password)

    client.post("/logout", follow_redirects=False)
    response = client.get("/painel", follow_redirects=False)

    assert response.status_code == 303


# --- Painel ---


def test_painel_with_session_shows_user(client: TestClient, user: User, user_password: str) -> None:
    _login(client, user, user_password)

    response = client.get("/painel")

    assert response.status_code == 200
    assert user.full_name in response.text


def test_painel_shows_automations_and_recent_runs(
    client: TestClient, session: Session, user: User, user_password: str
) -> None:
    automation = _create_automation(session)
    agora = datetime.now(UTC)
    session.add(
        Run(
            automation_id=automation.id,
            status=RunStatus.FAILED,
            started_at=agora - timedelta(minutes=2),
            finished_at=agora - timedelta(minutes=1),
            error_message="Timeout no portal fictício",
        )
    )
    session.commit()
    _login(client, user, user_password)

    response = client.get("/painel")

    assert response.status_code == 200
    assert "robo-painel-teste" in response.text
    assert "Falhando" in response.text
    assert "Timeout no portal fictício" in response.text
    assert f"/painel/automacoes/{automation.id}" in response.text


def test_painel_shows_hours_saved(
    client: TestClient, session: Session, user: User, user_password: str
) -> None:
    automation = _create_automation(session, name="robo-economia", minutes_saved=45)
    agora = datetime.now(UTC)
    for minutos_atras in (10, 5):
        session.add(
            Run(
                automation_id=automation.id,
                status=RunStatus.SUCCEEDED,
                started_at=agora - timedelta(minutes=minutos_atras),
                finished_at=agora - timedelta(minutes=minutos_atras - 1),
            )
        )
    session.commit()
    _login(client, user, user_password)

    response = client.get("/painel")

    assert "Horas economizadas" in response.text
    # 2 execuções × 45 min = 1,5 h.
    # Conferido na janela de 30 dias, que não depende da hora em que o teste roda.
    assert "1,5 h nos últimos 30 dias" in response.text


def test_dados_partial_returns_only_the_fragment(
    client: TestClient, user: User, user_password: str
) -> None:
    _login(client, user, user_password)

    response = client.get("/painel/dados")

    assert response.status_code == 200
    assert "Execuções hoje" in response.text
    assert "<html" not in response.text


def test_dados_without_session_asks_htmx_to_redirect(client: TestClient) -> None:
    response = client.get("/painel/dados")

    assert response.headers["HX-Redirect"] == "/login"


def test_static_css_is_served(client: TestClient) -> None:
    response = client.get("/static/painel.css")

    assert response.status_code == 200
    assert "--fundo" in response.text


# --- Página da automação ---


def test_automation_page_shows_details_and_keys_section(
    client: TestClient, session: Session, user: User, user_password: str
) -> None:
    automation = _create_automation(session, minutes_saved=15)
    _login(client, user, user_password)

    response = client.get(f"/painel/automacoes/{automation.id}")

    assert response.status_code == 200
    assert "robo-painel-teste" in response.text
    assert "Chaves de API" in response.text
    assert "Sem execuções" in response.text
    assert "15 min" in response.text


def test_automation_page_not_found(client: TestClient, user: User, user_password: str) -> None:
    _login(client, user, user_password)

    response = client.get("/painel/automacoes/99999")

    assert response.status_code == 404
    assert "Automação não encontrada" in response.text


# --- Edição pela tela ---

# O que o formulário envia com a janela padrão: todos os dias marcados, das 00:00, fim vazio.
JANELA_PADRAO: dict[str, object] = {
    "dias": ["0", "1", "2", "3", "4", "5", "6"],
    "inicio": "00:00",
    "fim": "",
}


def test_edit_automation_saves_and_reloads_the_page(
    client: TestClient, session: Session, user: User, user_password: str
) -> None:
    automation = _create_automation(session)
    _login(client, user, user_password)

    response = client.post(
        f"/painel/automacoes/{automation.id}/editar",
        data={
            "intervalo": "30",
            "minutos": "12",
            "descricao": "Envia um e-mail fictício",
            "ativa": "sim",
        }
        | JANELA_PADRAO,
    )

    assert response.headers["HX-Redirect"] == f"/painel/automacoes/{automation.id}?salvo=1"
    session.refresh(automation)
    assert automation.heartbeat_interval_min == 30
    assert automation.minutes_saved_per_run == 12
    assert automation.description == "Envia um e-mail fictício"
    assert automation.active is True


def test_edit_with_invalid_values_shows_error_and_keeps_input(
    client: TestClient, session: Session, user: User, user_password: str
) -> None:
    automation = _create_automation(session)
    _login(client, user, user_password)

    response = client.post(
        f"/painel/automacoes/{automation.id}/editar",
        data={"intervalo": "0", "minutos": "5", "ativa": "sim"} | JANELA_PADRAO,
    )

    assert response.status_code == 200  # 200 de propósito: o HTMX não troca respostas de erro
    assert "Confira os campos" in response.text
    assert 'value="0"' in response.text  # o que a pessoa digitou continua no campo
    session.refresh(automation)
    assert automation.heartbeat_interval_min == 60  # nada foi gravado


def test_unchecking_active_pauses_the_automation(
    client: TestClient, session: Session, user: User, user_password: str
) -> None:
    automation = _create_automation(session)
    _login(client, user, user_password)

    # Sem o campo "ativa": é o que o navegador envia com o checkbox desmarcado.
    client.post(
        f"/painel/automacoes/{automation.id}/editar",
        data={"intervalo": "60", "minutos": "0"} | JANELA_PADRAO,
    )
    page = client.get(f"/painel/automacoes/{automation.id}")

    session.refresh(automation)
    assert automation.active is False
    assert "Inativa" in page.text


def test_saved_message_appears_after_redirect(
    client: TestClient, session: Session, user: User, user_password: str
) -> None:
    automation = _create_automation(session)
    _login(client, user, user_password)

    response = client.get(f"/painel/automacoes/{automation.id}?salvo=1")

    assert "Alterações salvas." in response.text


def test_edit_without_session_asks_htmx_to_redirect(client: TestClient, session: Session) -> None:
    automation = _create_automation(session)

    response = client.post(
        f"/painel/automacoes/{automation.id}/editar",
        data={"intervalo": "30", "minutos": "0"} | JANELA_PADRAO,
    )

    assert response.headers["HX-Redirect"] == "/login"


# --- Chaves pela tela ---


def test_generated_key_is_shown_only_once(
    client: TestClient, session: Session, user: User, user_password: str
) -> None:
    automation = _create_automation(session)
    _login(client, user, user_password)

    response = client.post(
        f"/painel/automacoes/{automation.id}/chaves", data={"nome": "chave-teste"}
    )
    raw_key = re.search(r'id="nova-chave">([^<]+)<', response.text)
    assert raw_key is not None
    assert raw_key.group(1).startswith("torre_")
    assert response.headers["Cache-Control"] == "no-store"

    page = client.get(f"/painel/automacoes/{automation.id}")

    assert raw_key.group(1) not in page.text  # a chave completa sumiu
    assert raw_key.group(1)[:12] in page.text  # só o prefixo continua visível


def test_key_generated_on_panel_works_on_the_api(
    client: TestClient, session: Session, user: User, user_password: str
) -> None:
    automation = _create_automation(session)
    _login(client, user, user_password)
    raw_key = _generate_key(client, automation.id)

    response = client.post(f"/automations/{automation.id}/runs", headers={"X-API-Key": raw_key})

    assert response.status_code == 201


def test_short_key_name_shows_error_in_the_fragment(
    client: TestClient, session: Session, user: User, user_password: str
) -> None:
    automation = _create_automation(session)
    _login(client, user, user_password)

    response = client.post(f"/painel/automacoes/{automation.id}/chaves", data={"nome": "ab"})

    assert response.status_code == 200  # 200 de propósito: o HTMX não troca respostas de erro
    assert "precisa ter de 3 a 100 caracteres" in response.text


def test_revoked_key_on_panel_is_refused_by_the_api(
    client: TestClient, session: Session, user: User, user_password: str
) -> None:
    automation = _create_automation(session)
    _login(client, user, user_password)
    raw_key = _generate_key(client, automation.id)
    api_key = session.scalars(select(ApiKey)).one()

    response = client.post(f"/painel/automacoes/{automation.id}/chaves/{api_key.id}/revogar")

    assert response.status_code == 200
    assert "Revogada em" in response.text
    api_response = client.post(f"/automations/{automation.id}/runs", headers={"X-API-Key": raw_key})
    assert api_response.status_code == 401


def test_key_actions_without_session_ask_htmx_to_redirect(
    client: TestClient, session: Session
) -> None:
    automation = _create_automation(session)

    response = client.post(
        f"/painel/automacoes/{automation.id}/chaves", data={"nome": "chave-teste"}
    )

    assert response.headers["HX-Redirect"] == "/login"
