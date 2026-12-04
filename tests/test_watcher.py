from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from torre.models import Automation, Incident, Run
from torre.repositories.dashboard import SqlAlchemyDashboardRepository
from torre.repositories.incidents import SqlAlchemyIncidentRepository
from torre.schemas import RunStatus
from torre.services.dashboard import Health
from torre.services.watcher import WatcherService

NOW = datetime(2026, 12, 4, 15, 0, tzinfo=UTC)


class FakeMonitoring:
    """Automações e execuções em memória."""

    def __init__(self, automations: list[Automation], runs: list[Run]) -> None:
        self.automations = automations
        self.runs = runs

    def list_automations(self) -> list[Automation]:
        return list(self.automations)

    def last_run_by_automation(self) -> dict[int, Run]:
        latest: dict[int, Run] = {}
        for run in sorted(self.runs, key=lambda r: r.id):
            latest[run.automation_id] = run
        return latest


class FakeIncidentRepository:
    """Incidentes em memória."""

    def __init__(self) -> None:
        self.items: list[Incident] = []
        self._next_id = 1

    def list_open_by_automation(self) -> dict[int, Incident]:
        return {i.automation_id: i for i in self.items if i.closed_at is None}

    def add(self, incident: Incident) -> Incident:
        incident.id = self._next_id
        self._next_id += 1
        self.items.append(incident)
        return incident

    def save(self, incident: Incident) -> Incident:
        return incident


class Clock:
    """Relógio que o teste adianta quando quiser."""

    def __init__(self) -> None:
        self.now = NOW

    def __call__(self) -> datetime:
        return self.now


def _run(id: int, status: str, minutes_ago: int) -> Run:
    started = NOW - timedelta(minutes=minutes_ago)
    finished = None if status == RunStatus.RUNNING else started + timedelta(seconds=30)
    return Run(id=id, automation_id=1, status=status, started_at=started, finished_at=finished)


class Cenario:
    """Monta o vigia com peças falsas: uma automação com intervalo de 60 min."""

    def __init__(self, runs: list[Run], active: bool = True) -> None:
        self.automation = Automation(
            id=1,
            name="robo",
            platform="python",
            heartbeat_interval_min=60,
            active=active,
            minutes_saved_per_run=0,
        )
        self.monitoring = FakeMonitoring([self.automation], runs)
        self.incidents = FakeIncidentRepository()
        self.clock = Clock()
        self.service = WatcherService(self.monitoring, self.incidents, clock=self.clock)

    @property
    def open_incidents(self) -> list[Incident]:
        return [i for i in self.incidents.items if i.closed_at is None]


# --- Abrir ---


def test_healthy_automation_opens_nothing() -> None:
    cenario = Cenario([_run(1, RunStatus.SUCCEEDED, minutes_ago=30)])

    result = cenario.service.check()

    assert result.opened == []
    assert result.closed == []


def test_late_automation_opens_one_incident() -> None:
    cenario = Cenario([_run(1, RunStatus.SUCCEEDED, minutes_ago=90)])

    result = cenario.service.check()

    assert [i.kind for i in result.opened] == [Health.LATE]
    assert result.opened[0].opened_at == NOW


def test_failed_run_opens_failing_incident() -> None:
    cenario = Cenario([_run(1, RunStatus.FAILED, minutes_ago=5)])

    result = cenario.service.check()

    assert [i.kind for i in result.opened] == [Health.FAILING]


def test_automation_that_never_ran_opens_nothing() -> None:
    cenario = Cenario([])

    assert cenario.service.check().opened == []


def test_same_problem_is_not_reopened_every_round() -> None:
    cenario = Cenario([_run(1, RunStatus.SUCCEEDED, minutes_ago=90)])
    cenario.service.check()

    cenario.clock.now = NOW + timedelta(minutes=1)
    second = cenario.service.check()

    assert second.opened == []
    assert len(cenario.incidents.items) == 1


# --- Encerrar ---


def test_recovery_closes_the_incident() -> None:
    cenario = Cenario([_run(1, RunStatus.SUCCEEDED, minutes_ago=90)])
    cenario.service.check()

    cenario.monitoring.runs.append(_run(2, RunStatus.SUCCEEDED, minutes_ago=0))
    cenario.clock.now = NOW + timedelta(minutes=1)
    result = cenario.service.check()

    assert len(result.closed) == 1
    assert result.closed[0].closed_at == NOW + timedelta(minutes=1)
    assert cenario.open_incidents == []


def test_problem_change_closes_the_old_and_opens_the_new() -> None:
    cenario = Cenario([_run(1, RunStatus.SUCCEEDED, minutes_ago=90)])  # atrasada
    cenario.service.check()

    cenario.monitoring.runs.append(_run(2, RunStatus.FAILED, minutes_ago=0))  # voltou, mas falhou
    result = cenario.service.check()

    assert [i.kind for i in result.closed] == [Health.LATE]
    assert [i.kind for i in result.opened] == [Health.FAILING]
    assert len(cenario.open_incidents) == 1


def test_pausing_the_automation_closes_the_incident() -> None:
    cenario = Cenario([_run(1, RunStatus.SUCCEEDED, minutes_ago=90)])
    cenario.service.check()

    cenario.automation.active = False
    result = cenario.service.check()

    assert len(result.closed) == 1
    assert result.opened == []


# --- Banco de verdade (integração) ---


def _automation_in_db(session: Session) -> Automation:
    automation = Automation(name="robo-vigia", platform="python", heartbeat_interval_min=60)
    session.add(automation)
    session.commit()
    return automation


def test_watcher_with_real_database(session: Session) -> None:
    agora = datetime.now(UTC)
    automation = _automation_in_db(session)
    session.add(
        Run(
            automation_id=automation.id,
            status=RunStatus.SUCCEEDED,
            started_at=agora - timedelta(hours=2),
            finished_at=agora - timedelta(minutes=119),
        )
    )
    session.commit()
    service = WatcherService(
        SqlAlchemyDashboardRepository(session),
        SqlAlchemyIncidentRepository(session),
        clock=lambda: agora,
    )

    first = service.check()
    second = service.check()

    assert len(first.opened) == 1
    assert second.opened == []
    stored = session.scalars(select(Incident)).one()
    assert stored.kind == Health.LATE
    assert stored.closed_at is None


def test_sql_list_open_ignores_closed_incidents(session: Session) -> None:
    agora = datetime.now(UTC)
    automation = _automation_in_db(session)
    session.add(
        Incident(
            automation_id=automation.id,
            kind=Health.LATE,
            opened_at=agora - timedelta(hours=1),
            closed_at=agora - timedelta(minutes=30),
        )
    )
    session.add(
        Incident(
            automation_id=automation.id,
            kind=Health.FAILING,
            opened_at=agora - timedelta(minutes=10),
        )
    )
    session.commit()

    open_incidents = SqlAlchemyIncidentRepository(session).list_open_by_automation()

    assert len(open_incidents) == 1
    assert open_incidents[automation.id].kind == Health.FAILING


def test_database_allows_only_one_open_incident_per_automation(session: Session) -> None:
    agora = datetime.now(UTC)
    automation = _automation_in_db(session)
    session.add(Incident(automation_id=automation.id, kind=Health.LATE, opened_at=agora))
    session.commit()

    session.add(Incident(automation_id=automation.id, kind=Health.FAILING, opened_at=agora))
    with pytest.raises(IntegrityError):
        session.commit()
    session.rollback()
