"""Opção "só dias úteis": sábado e domingo não contam para o atraso.

Datas de referência (dezembro de 2026, horário de Brasília = UTC-3):
quinta 10/12, sexta 11/12, sábado 12/12, domingo 13/12, segunda 14/12.
"""

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from torre.models import Automation, Run, User
from torre.schemas import RunStatus
from torre.services.dashboard import Health, compute_health, next_run_deadline

# Um robô diário que roda às 10h de Brasília, com 1 hora de folga: 25 h = 1500 min.
DAILY_WITH_MARGIN = 1500


def _automation(weekdays_only: bool, heartbeat: int = DAILY_WITH_MARGIN) -> Automation:
    return Automation(
        id=1,
        name="robo-dias-uteis",
        platform="python",
        heartbeat_interval_min=heartbeat,
        weekdays_only=weekdays_only,
        active=True,
    )


def _run_at(started: datetime) -> Run:
    return Run(
        id=1,
        automation_id=1,
        status=RunStatus.SUCCEEDED,
        started_at=started,
        finished_at=started + timedelta(seconds=10),
    )


def _utc(day: int, hour: int, minute: int = 0) -> datetime:
    return datetime(2026, 12, day, hour, minute, tzinfo=UTC)


FRIDAY_10H = _utc(11, 13)  # sexta, 10h em Brasília
THURSDAY_10H = _utc(10, 13)  # quinta, 10h em Brasília


# --- Regra de saúde ---


@pytest.mark.parametrize(
    ("weekdays_only", "now", "expected"),
    [
        (False, _utc(12, 15), Health.LATE),  # sábado 12h: sem a opção, já está atrasada
        (True, _utc(12, 15), Health.OK),  # sábado 12h: com a opção, o fim de semana não conta
        (True, _utc(13, 23), Health.OK),  # domingo 20h
        (True, _utc(14, 12), Health.OK),  # segunda 9h: ainda antes da execução de segunda
        (True, _utc(14, 14, 1), Health.LATE),  # segunda 11h01: passou do prazo
    ],
    ids=["sem-opcao-sabado", "sabado", "domingo", "segunda-cedo", "segunda-atrasada"],
)
def test_weekend_after_friday_run(weekdays_only: bool, now: datetime, expected: Health) -> None:
    assert compute_health(_automation(weekdays_only), _run_at(FRIDAY_10H), now) == expected


def test_missing_a_weekday_run_is_still_late() -> None:
    # Rodou na quinta e não rodou na sexta: na sexta às 11h01 já está atrasada.
    now = _utc(11, 14, 1)

    assert compute_health(_automation(True), _run_at(THURSDAY_10H), now) == Health.LATE


def test_deadline_moves_from_saturday_to_monday_same_time() -> None:
    deadline = next_run_deadline(_automation(True), _run_at(FRIDAY_10H))

    assert deadline == _utc(14, 14)  # segunda, 11h em Brasília


def test_weekend_is_checked_in_brasilia_time_not_utc() -> None:
    # Quinta às 23h30 em Brasília = sexta às 02h30 em UTC. Com 24 h de intervalo, o prazo é
    # sexta às 23h30 em Brasília: um dia útil, mesmo já sendo sábado em UTC.
    run = _run_at(_utc(11, 2, 30))

    deadline = next_run_deadline(_automation(True, heartbeat=1440), run)

    assert deadline == _utc(12, 2, 30)


# --- API ---


@pytest.fixture
def api(client: TestClient, auth_headers: dict[str, str]) -> TestClient:
    client.headers.update(auth_headers)
    return client


def test_api_accepts_weekly_interval_with_margin(api: TestClient) -> None:
    # Semanal com 1 h de folga: 7 dias (10080) + 60 = 10140 min.
    response = api.post(
        "/automations",
        json={
            "name": "robo-semanal",
            "platform": "python",
            "heartbeat_interval_min": 10140,
            "weekdays_only": True,
        },
    )

    assert response.status_code == 201
    body = response.json()
    assert body["heartbeat_interval_min"] == 10140
    assert body["weekdays_only"] is True


def test_api_accepts_the_eight_day_maximum(api: TestClient) -> None:
    response = api.post(
        "/automations",
        json={"name": "robo-limite", "platform": "python", "heartbeat_interval_min": 11520},
    )

    assert response.status_code == 201


def test_api_weekdays_only_defaults_to_false(api: TestClient) -> None:
    response = api.post(
        "/automations",
        json={"name": "robo-padrao", "platform": "python", "heartbeat_interval_min": 60},
    )

    assert response.json()["weekdays_only"] is False


def test_api_patch_turns_weekdays_only_on(api: TestClient) -> None:
    created = api.post(
        "/automations",
        json={"name": "robo-patch", "platform": "python", "heartbeat_interval_min": 60},
    ).json()

    response = api.patch(f"/automations/{created['id']}", json={"weekdays_only": True})

    assert response.status_code == 200
    assert response.json()["weekdays_only"] is True
    assert response.json()["heartbeat_interval_min"] == 60  # não foi enviado: continua igual


# --- Painel ---


def test_panel_checkbox_saves_weekdays_only(
    client: TestClient, session: Session, user: User, user_password: str
) -> None:
    automation = Automation(name="robo-tela", platform="python", heartbeat_interval_min=60)
    session.add(automation)
    session.commit()
    client.post("/login", data={"email": user.email, "senha": user_password})

    response = client.post(
        f"/painel/automacoes/{automation.id}/editar",
        data={"intervalo": "1500", "dias_uteis": "sim", "minutos": "0", "ativa": "sim"},
    )
    page = client.get(f"/painel/automacoes/{automation.id}")

    assert response.headers["HX-Redirect"] == f"/painel/automacoes/{automation.id}?salvo=1"
    session.refresh(automation)
    assert automation.heartbeat_interval_min == 1500
    assert automation.weekdays_only is True
    assert "só dias úteis" in page.text
