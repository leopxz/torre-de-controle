from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.orm import Session

from torre.models import Automation, Run
from torre.repositories.dashboard import SqlAlchemyDashboardRepository
from torre.schemas import RunStatus
from torre.services.dashboard import DashboardService, Health, compute_health

# 15h em UTC = 12h em Brasília. "Hoje" começa às 03h em UTC.
NOW = datetime(2026, 12, 3, 15, 0, tzinfo=UTC)


def _automation(
    id: int, name: str, heartbeat: int = 60, active: bool = True, minutes: int = 0
) -> Automation:
    return Automation(
        id=id,
        name=name,
        platform="python",
        heartbeat_interval_min=heartbeat,
        active=active,
        minutes_saved_per_run=minutes,
    )


def _run(
    id: int,
    automation_id: int,
    status: str,
    minutes_ago: int,
    duration_s: int | None = None,
) -> Run:
    started = NOW - timedelta(minutes=minutes_ago)
    finished = started + timedelta(seconds=duration_s) if duration_s is not None else None
    return Run(
        id=id, automation_id=automation_id, status=status, started_at=started, finished_at=finished
    )


class FakeDashboardRepository:
    """Repositório em memória: testa as regras sem precisar do banco."""

    def __init__(self, automations: list[Automation], runs: list[Run]) -> None:
        self._automations = automations
        self._runs = runs

    def list_automations(self) -> list[Automation]:
        return sorted(self._automations, key=lambda a: a.name)

    def list_runs_started_since(self, since: datetime) -> list[Run]:
        return [run for run in self._runs if run.started_at >= since]

    def list_recent_runs(self, limit: int) -> list[Run]:
        return sorted(self._runs, key=lambda r: r.id, reverse=True)[:limit]

    def last_run_by_automation(self) -> dict[int, Run]:
        latest: dict[int, Run] = {}
        for run in sorted(self._runs, key=lambda r: r.id):
            latest[run.automation_id] = run
        return latest


def _service(automations: list[Automation], runs: list[Run]) -> DashboardService:
    return DashboardService(FakeDashboardRepository(automations, runs), clock=lambda: NOW)


# --- Indicadores ---


def test_runs_today_ignore_yesterday() -> None:
    runs = [
        _run(1, 1, RunStatus.SUCCEEDED, minutes_ago=13 * 60, duration_s=10),  # 23h de ontem
        _run(2, 1, RunStatus.SUCCEEDED, minutes_ago=60, duration_s=10),
    ]

    kpis = _service([_automation(1, "robo")], runs).overview().kpis

    assert kpis.runs_today == 1


def test_failures_and_success_rate() -> None:
    runs = [
        _run(1, 1, RunStatus.SUCCEEDED, 50, 10),
        _run(2, 1, RunStatus.SUCCEEDED, 40, 10),
        _run(3, 1, RunStatus.SUCCEEDED, 30, 10),
        _run(4, 1, RunStatus.FAILED, 20, 10),
        _run(5, 1, RunStatus.RUNNING, 10),
    ]

    kpis = _service([_automation(1, "robo")], runs).overview().kpis

    assert kpis.runs_today == 5
    assert kpis.failures_today == 1
    assert kpis.success_rate == 0.75  # 3 de 4 finalizadas; a que está rodando não conta


def test_success_rate_is_none_without_finished_runs() -> None:
    runs = [_run(1, 1, RunStatus.RUNNING, 5)]

    kpis = _service([_automation(1, "robo")], runs).overview().kpis

    assert kpis.success_rate is None


def test_avg_duration_ignores_running_runs() -> None:
    runs = [
        _run(1, 1, RunStatus.SUCCEEDED, 30, duration_s=30),
        _run(2, 1, RunStatus.FAILED, 20, duration_s=90),
        _run(3, 1, RunStatus.RUNNING, 5),
    ]

    kpis = _service([_automation(1, "robo")], runs).overview().kpis

    assert kpis.avg_duration_seconds == 60.0


def test_active_automations_counts_only_active() -> None:
    automations = [_automation(1, "ativa"), _automation(2, "parada", active=False)]

    kpis = _service(automations, []).overview().kpis

    assert kpis.active_automations == 1


# --- Horas economizadas ---


def test_hours_saved_count_only_succeeded_runs() -> None:
    runs = [
        _run(1, 1, RunStatus.SUCCEEDED, 50, 10),
        _run(2, 1, RunStatus.SUCCEEDED, 40, 10),
        _run(3, 1, RunStatus.FAILED, 30, 10),
        _run(4, 1, RunStatus.RUNNING, 10),
    ]

    kpis = _service([_automation(1, "robo", minutes=30)], runs).overview().kpis

    assert kpis.hours_saved_today == 1.0  # 2 sucessos × 30 min; falha e em andamento não contam


def test_hours_saved_last_30_days_include_previous_days() -> None:
    runs = [
        _run(1, 1, RunStatus.SUCCEEDED, minutes_ago=31 * 24 * 60, duration_s=10),  # fora da janela
        _run(2, 1, RunStatus.SUCCEEDED, minutes_ago=13 * 60, duration_s=10),  # ontem
        _run(3, 1, RunStatus.SUCCEEDED, minutes_ago=60, duration_s=10),  # hoje
    ]

    kpis = _service([_automation(1, "robo", minutes=60)], runs).overview().kpis

    assert kpis.hours_saved_today == 1.0
    assert kpis.hours_saved_30d == 2.0


# --- Saúde ---


@pytest.mark.parametrize(
    ("active", "last_run", "expected"),
    [
        (False, _run(1, 1, RunStatus.SUCCEEDED, 5, 10), Health.INACTIVE),
        (True, None, Health.NEVER_RAN),
        (True, _run(1, 1, RunStatus.FAILED, 5, 10), Health.FAILING),
        (True, _run(1, 1, RunStatus.SUCCEEDED, 61, 10), Health.LATE),
        (True, _run(1, 1, RunStatus.RUNNING, 90), Health.LATE),
        (True, _run(1, 1, RunStatus.SUCCEEDED, 30, 10), Health.OK),
    ],
    ids=["inativa", "nunca-rodou", "falhando", "atrasada", "travada-rodando", "saudavel"],
)
def test_compute_health(active: bool, last_run: Run | None, expected: Health) -> None:
    automation = _automation(1, "robo", heartbeat=60, active=active)

    assert compute_health(automation, last_run, NOW) == expected


# --- Execuções recentes ---


def test_recent_runs_are_newest_first_with_automation_name() -> None:
    automations = [_automation(1, "robo-a"), _automation(2, "robo-b")]
    runs = [
        _run(1, 1, RunStatus.SUCCEEDED, 30, 10),
        _run(2, 2, RunStatus.FAILED, 20, 45),
        _run(3, 1, RunStatus.RUNNING, 5),
    ]

    recent = _service(automations, runs).overview().recent_runs

    assert [item.run.id for item in recent] == [3, 2, 1]
    assert recent[1].automation_name == "robo-b"
    assert recent[1].duration_seconds == 45


# --- A consulta SQL de verdade (integração) ---


def test_sql_last_run_by_automation_returns_latest(session: Session) -> None:
    robo_a = Automation(name="robo-a", platform="python", heartbeat_interval_min=60)
    robo_b = Automation(name="robo-b", platform="python", heartbeat_interval_min=60)
    session.add_all([robo_a, robo_b])
    session.commit()

    session.add(Run(automation_id=robo_a.id, status=RunStatus.FAILED))
    session.commit()
    session.add(Run(automation_id=robo_a.id, status=RunStatus.SUCCEEDED))
    session.commit()
    session.add(Run(automation_id=robo_b.id, status=RunStatus.RUNNING))
    session.commit()

    latest = SqlAlchemyDashboardRepository(session).last_run_by_automation()

    assert len(latest) == 2
    assert latest[robo_a.id].status == RunStatus.SUCCEEDED
    assert latest[robo_b.id].status == RunStatus.RUNNING
