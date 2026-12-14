"""Janela de operação: dias e horários em que a automação deve rodar.

O intervalo só conta o tempo DENTRO da janela. Fora dela, o relógio fica parado.

Datas de referência (dezembro de 2026, horário de Brasília = UTC-3):
quinta 10/12, sexta 11/12, sábado 12/12, domingo 13/12, segunda 14/12, terça 15/12.
"""

from datetime import UTC, datetime, time, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from torre.models import Automation, Run, User
from torre.schemas import ALL_DAYS, WEEKDAYS, RunStatus
from torre.services.dashboard import LOCAL_TZ, Health, compute_health, next_run_deadline
from torre.web.formatters import format_days, format_window

# Um robô diário que roda às 10h de Brasília, com 1 hora de folga: 25 h = 1500 min.
DAILY_WITH_MARGIN = 1500
# Seg a sáb, como o agendamento do Windows "126" (segunda a sábado).
MONDAY_TO_SATURDAY = [0, 1, 2, 3, 4, 5]


def _automation(
    days: list[int] | None = None,
    heartbeat: int = DAILY_WITH_MARGIN,
    start: time = time(0),
    end: time | None = None,
) -> Automation:
    return Automation(
        id=1,
        name="robo-janela",
        platform="python",
        heartbeat_interval_min=heartbeat,
        active_days=list(ALL_DAYS) if days is None else days,
        window_start=start,
        window_end=end,
        active=True,
    )


def _monitor() -> Automation:
    """Como o monitor de incidentes: a cada 5 min, seg a sáb, das 07h à meia-noite, 15 min."""
    return _automation(days=MONDAY_TO_SATURDAY, heartbeat=15, start=time(7))


def _run_at(started: datetime) -> Run:
    return Run(
        id=1,
        automation_id=1,
        status=RunStatus.SUCCEEDED,
        started_at=started,
        finished_at=started + timedelta(seconds=10),
    )


def _local(day: int, hour: int, minute: int = 0) -> datetime:
    """Um horário de Brasília em dezembro de 2026, já convertido para UTC (como no banco)."""
    return datetime(2026, 12, day, hour, minute, tzinfo=LOCAL_TZ).astimezone(UTC)


FRIDAY_10H = _local(11, 10)
THURSDAY_10H = _local(10, 10)


# --- Seg a sex, o dia inteiro: o antigo "só dias úteis" continua igual ---


@pytest.mark.parametrize(
    ("days", "now", "expected"),
    [
        (ALL_DAYS, _local(12, 12), Health.LATE),  # sábado 12h: todos os dias contam
        (WEEKDAYS, _local(12, 12), Health.OK),  # sábado 12h: o fim de semana não conta
        (WEEKDAYS, _local(13, 20), Health.OK),  # domingo 20h
        (WEEKDAYS, _local(14, 9), Health.OK),  # segunda 9h: ainda antes da execução de segunda
        (WEEKDAYS, _local(14, 11, 1), Health.LATE),  # segunda 11h01: passou do prazo
    ],
    ids=["todos-os-dias-sabado", "sabado", "domingo", "segunda-cedo", "segunda-atrasada"],
)
def test_weekend_after_friday_run(days: list[int], now: datetime, expected: Health) -> None:
    assert compute_health(_automation(days), _run_at(FRIDAY_10H), now) == expected


def test_missing_a_weekday_run_is_still_late() -> None:
    # Rodou na quinta e não rodou na sexta: na sexta às 11h01 já está atrasada.
    automation = _automation(WEEKDAYS)

    assert compute_health(automation, _run_at(THURSDAY_10H), _local(11, 11, 1)) == Health.LATE


def test_weekdays_deadline_moves_from_saturday_to_monday_same_time() -> None:
    deadline = next_run_deadline(_automation(WEEKDAYS), _run_at(FRIDAY_10H))

    assert deadline == _local(14, 11)  # segunda, 11h


def test_window_is_checked_in_brasilia_time_not_utc() -> None:
    # Quinta às 23h30 em Brasília = sexta às 02h30 em UTC. Com 24 h de intervalo, o prazo é
    # sexta às 23h30 em Brasília: um dia útil, mesmo já sendo sábado em UTC.
    run = _run_at(_local(10, 23, 30))

    deadline = next_run_deadline(_automation(WEEKDAYS, heartbeat=1440), run)

    assert deadline == _local(11, 23, 30)


def test_all_days_whole_day_is_plain_elapsed_time() -> None:
    deadline = next_run_deadline(_automation(), _run_at(FRIDAY_10H))

    assert deadline == FRIDAY_10H + timedelta(minutes=DAILY_WITH_MARGIN)


def test_weekly_robot_with_margin() -> None:
    # Semanal (sexta 16h), todos os dias, 7 dias + 1 h: prazo na sexta seguinte às 17h.
    run = _run_at(_local(11, 16))

    assert next_run_deadline(_automation(heartbeat=10140), run) == _local(18, 17)


# --- Monitor: a cada poucos minutos, seg a sáb, das 07h à meia-noite ---


def test_monitor_deadline_inside_the_window() -> None:
    run = _run_at(_local(15, 10))  # terça 10h

    assert next_run_deadline(_monitor(), run) == _local(15, 10, 15)


@pytest.mark.parametrize(
    ("now", "expected"),
    [
        (_local(15, 10, 14), Health.OK),  # terça 10h14: dentro do prazo
        (_local(15, 10, 16), Health.LATE),  # terça 10h16: parou de rodar
    ],
)
def test_monitor_stopped_during_the_day_is_late(now: datetime, expected: Health) -> None:
    assert compute_health(_monitor(), _run_at(_local(15, 10)), now) == expected


def test_monitor_last_cycle_of_the_night_waits_for_the_morning() -> None:
    # Terça 23h55: sobram 5 min de janela; os outros 10 min contam a partir de quarta 07h.
    run = _run_at(_local(15, 23, 55))

    assert next_run_deadline(_monitor(), run) == _local(16, 7, 10)


@pytest.mark.parametrize(
    "now",
    [_local(16, 0, 30), _local(16, 3), _local(16, 6, 59), _local(16, 7, 9)],
    ids=["00h30", "03h", "06h59", "07h09"],
)
def test_monitor_is_not_late_overnight(now: datetime) -> None:
    run = _run_at(_local(15, 23, 55))

    assert compute_health(_monitor(), run, now) == Health.OK


def test_monitor_late_in_the_morning_if_it_does_not_start() -> None:
    run = _run_at(_local(15, 23, 55))

    assert compute_health(_monitor(), run, _local(16, 7, 11)) == Health.LATE


def test_monitor_saturday_night_skips_sunday() -> None:
    # Sábado 23h55 → segunda 07h10. O domingo inteiro fica fora da janela.
    run = _run_at(_local(12, 23, 55))

    deadline = next_run_deadline(_monitor(), run)

    assert deadline == _local(14, 7, 10)
    assert compute_health(_monitor(), run, _local(13, 15)) == Health.OK  # domingo 15h


def test_run_outside_the_window_counts_from_the_next_opening() -> None:
    # Um teste manual no domingo às 20h: o prazo conta a partir de segunda às 07h.
    run = _run_at(_local(13, 20))

    assert next_run_deadline(_monitor(), run) == _local(14, 7, 15)


def test_window_with_an_end_time() -> None:
    # Das 08h às 18h, todos os dias, 60 min: rodou às 17h30 → 30 min hoje + 30 min amanhã.
    automation = _automation(heartbeat=60, start=time(8), end=time(18))

    assert next_run_deadline(automation, _run_at(_local(15, 17, 30))) == _local(16, 8, 30)


def test_long_interval_in_a_short_window_skips_whole_weeks() -> None:
    # Só às segundas, das 07h às 08h (1 h por semana), 8 dias de intervalo = 192 semanas de
    # janela. A conta não pode andar dia a dia por 3 anos: pula as semanas inteiras.
    automation = _automation(days=[0], heartbeat=11520, start=time(7), end=time(8))
    run = _run_at(_local(14, 7))  # segunda 07h

    deadline = next_run_deadline(automation, run)

    assert deadline == _local(14, 8) + timedelta(weeks=191)


# --- Formatação no painel ---


@pytest.mark.parametrize(
    ("days", "expected"),
    [
        (ALL_DAYS, "todos os dias"),
        (WEEKDAYS, "seg a sex"),
        (MONDAY_TO_SATURDAY, "seg a sáb"),
        ([0, 2, 4], "seg, qua, sex"),
        ([5, 6], "sáb, dom"),
    ],
)
def test_format_days(days: list[int], expected: str) -> None:
    assert format_days(days) == expected


@pytest.mark.parametrize(
    ("automation", "expected"),
    [
        (_automation(), ""),
        (_automation(WEEKDAYS), "seg a sex"),
        (_monitor(), "seg a sáb, das 07:00 à meia-noite"),
        (_automation(start=time(8), end=time(18)), "todos os dias, das 08:00 às 18:00"),
    ],
    ids=["sem-janela", "dias-uteis", "monitor", "comercial"],
)
def test_format_window(automation: Automation, expected: str) -> None:
    assert format_window(automation) == expected


# --- API ---


@pytest.fixture
def api(client: TestClient, auth_headers: dict[str, str]) -> TestClient:
    client.headers.update(auth_headers)
    return client


def test_api_defaults_to_all_days_whole_day(api: TestClient) -> None:
    response = api.post(
        "/automations",
        json={"name": "robo-padrao", "platform": "python", "heartbeat_interval_min": 60},
    )

    body = response.json()
    assert body["active_days"] == ALL_DAYS
    assert body["window_start"] == "00:00:00"
    assert body["window_end"] is None


def test_api_creates_the_monitor_window(api: TestClient) -> None:
    response = api.post(
        "/automations",
        json={
            "name": "monitor-teste",
            "platform": "python",
            "heartbeat_interval_min": 15,
            "active_days": [5, 0, 1, 2, 3, 4, 4],
            "window_start": "07:00",
        },
    )

    assert response.status_code == 201
    body = response.json()
    assert body["active_days"] == MONDAY_TO_SATURDAY  # sem repetição e em ordem
    assert body["window_start"] == "07:00:00"
    assert body["window_end"] is None


@pytest.mark.parametrize(
    "extra",
    [
        {"active_days": []},
        {"active_days": [7]},
        {"active_days": [-1]},
        {"window_start": "18:00", "window_end": "08:00"},
        {"window_start": "08:00", "window_end": "08:00"},
    ],
    ids=["sem-dias", "dia-7", "dia-negativo", "fim-antes-do-inicio", "janela-vazia"],
)
def test_api_rejects_invalid_window(api: TestClient, extra: dict[str, object]) -> None:
    payload = {"name": "robo-invalido", "platform": "python", "heartbeat_interval_min": 60}

    response = api.post("/automations", json=payload | extra)

    assert response.status_code == 422


def test_api_patch_compares_end_with_the_saved_start(api: TestClient) -> None:
    created = api.post(
        "/automations",
        json={
            "name": "robo-patch",
            "platform": "python",
            "heartbeat_interval_min": 60,
            "window_start": "09:00",
        },
    ).json()

    invalid = api.patch(f"/automations/{created['id']}", json={"window_end": "08:00"})
    valid = api.patch(f"/automations/{created['id']}", json={"window_end": "18:00"})

    assert invalid.status_code == 422
    assert valid.status_code == 200
    assert valid.json()["window_start"] == "09:00:00"  # não foi enviado: continua igual
    assert valid.json()["window_end"] == "18:00:00"


def test_api_patch_can_clear_window_end(api: TestClient) -> None:
    created = api.post(
        "/automations",
        json={
            "name": "robo-meia-noite",
            "platform": "python",
            "heartbeat_interval_min": 60,
            "window_end": "18:00",
        },
    ).json()

    response = api.patch(f"/automations/{created['id']}", json={"window_end": None})

    assert response.status_code == 200
    assert response.json()["window_end"] is None


# --- Painel ---


def _login(client: TestClient, user: User, user_password: str) -> None:
    client.post("/login", data={"email": user.email, "senha": user_password})


def test_panel_saves_the_monitor_window(
    client: TestClient, session: Session, user: User, user_password: str
) -> None:
    automation = Automation(name="robo-tela", platform="python", heartbeat_interval_min=60)
    session.add(automation)
    session.commit()
    _login(client, user, user_password)

    response = client.post(
        f"/painel/automacoes/{automation.id}/editar",
        data={
            "intervalo": "15",
            "dias": ["0", "1", "2", "3", "4", "5"],
            "inicio": "07:00",
            "fim": "",
            "minutos": "0",
            "ativa": "sim",
        },
    )
    page = client.get(f"/painel/automacoes/{automation.id}")

    assert response.headers["HX-Redirect"] == f"/painel/automacoes/{automation.id}?salvo=1"
    session.refresh(automation)
    assert automation.heartbeat_interval_min == 15
    assert automation.active_days == MONDAY_TO_SATURDAY
    assert automation.window_start == time(7)
    assert automation.window_end is None
    assert "seg a sáb, das 07:00 à meia-noite" in page.text


@pytest.mark.parametrize(
    "janela",
    [
        {"inicio": "07:00", "fim": ""},  # sem nenhum dia marcado
        {"dias": ["0"], "inicio": "18:00", "fim": "08:00"},  # fim antes do início
    ],
    ids=["sem-dias", "fim-antes-do-inicio"],
)
def test_panel_shows_error_for_invalid_window(
    client: TestClient,
    session: Session,
    user: User,
    user_password: str,
    janela: dict[str, object],
) -> None:
    automation = Automation(name="robo-erro", platform="python", heartbeat_interval_min=60)
    session.add(automation)
    session.commit()
    _login(client, user, user_password)

    response = client.post(
        f"/painel/automacoes/{automation.id}/editar",
        data={"intervalo": "60", "minutos": "0", "ativa": "sim"} | janela,
    )

    assert response.status_code == 200
    assert "HX-Redirect" not in response.headers
    assert "Marque pelo menos um dia" in response.text
    session.refresh(automation)
    assert automation.active_days == ALL_DAYS  # nada foi gravado
