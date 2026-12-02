from collections.abc import Sequence
from datetime import UTC, datetime

import pytest

from torre.exceptions import (
    AutomationNameConflictError,
    AutomationNotFoundError,
    RunAlreadyFinishedError,
    RunNotFoundError,
)
from torre.models import Automation, Run
from torre.schemas import AutomationCreate, Platform, RunStatus
from torre.services.automations import AutomationService
from torre.services.runs import RunService


class FakeAutomationRepository:
    """Repositório falso, em memória: cumpre o mesmo contrato, sem banco."""

    def __init__(self) -> None:
        self.items: dict[int, Automation] = {}
        self._next_id = 1

    def add(self, automation: Automation) -> Automation:
        automation.id = self._next_id
        automation.active = True
        automation.created_at = datetime.now(UTC)
        self.items[automation.id] = automation
        self._next_id += 1
        return automation

    def get(self, automation_id: int) -> Automation | None:
        return self.items.get(automation_id)

    def get_by_name(self, name: str) -> Automation | None:
        return next((a for a in self.items.values() if a.name == name), None)

    def list_all(self) -> Sequence[Automation]:
        return list(self.items.values())

    def delete(self, automation: Automation) -> None:
        del self.items[automation.id]


class FakeRunRepository:
    """Repositório falso de execuções."""

    def __init__(self) -> None:
        self.items: dict[int, Run] = {}
        self._next_id = 1

    def add(self, run: Run) -> Run:
        run.id = self._next_id
        run.started_at = datetime.now(UTC)
        self.items[run.id] = run
        self._next_id += 1
        return run

    def get(self, run_id: int) -> Run | None:
        return self.items.get(run_id)

    def list_by_automation(self, automation_id: int) -> Sequence[Run]:
        runs = [r for r in self.items.values() if r.automation_id == automation_id]
        return sorted(runs, key=lambda r: r.id, reverse=True)

    def save(self, run: Run) -> Run:
        return run


def _data(name: str = "monitor-incidentes") -> AutomationCreate:
    return AutomationCreate(name=name, platform=Platform.PYTHON, heartbeat_interval_min=10)


# --- AutomationService ---


@pytest.fixture
def service() -> AutomationService:
    return AutomationService(FakeAutomationRepository())


def test_create_returns_automation_with_id(service: AutomationService) -> None:
    automation = service.create(_data())

    assert automation.id == 1
    assert automation.name == "monitor-incidentes"


def test_create_rejects_duplicate_name(service: AutomationService) -> None:
    service.create(_data("elogio-diario"))

    with pytest.raises(AutomationNameConflictError):
        service.create(_data("elogio-diario"))


def test_get_unknown_raises_not_found(service: AutomationService) -> None:
    with pytest.raises(AutomationNotFoundError):
        service.get(99)


def test_delete_removes_automation(service: AutomationService) -> None:
    automation = service.create(_data())

    service.delete(automation.id)

    with pytest.raises(AutomationNotFoundError):
        service.get(automation.id)


def test_delete_unknown_raises_not_found(service: AutomationService) -> None:
    with pytest.raises(AutomationNotFoundError):
        service.delete(99)


# --- RunService ---


@pytest.fixture
def automations() -> FakeAutomationRepository:
    repo = FakeAutomationRepository()
    repo.add(Automation(name="monitor-incidentes", platform="python", heartbeat_interval_min=10))
    return repo


@pytest.fixture
def run_service(automations: FakeAutomationRepository) -> RunService:
    return RunService(runs=FakeRunRepository(), automations=automations)


def test_start_creates_running_run(run_service: RunService) -> None:
    run = run_service.start(automation_id=1)

    assert run.status == RunStatus.RUNNING
    assert run.finished_at is None


def test_start_for_unknown_automation_raises(run_service: RunService) -> None:
    with pytest.raises(AutomationNotFoundError):
        run_service.start(automation_id=99)


def test_finish_marks_succeeded(run_service: RunService) -> None:
    run = run_service.start(automation_id=1)

    finished = run_service.finish(run.id)

    assert finished.status == RunStatus.SUCCEEDED
    assert finished.finished_at is not None


def test_fail_records_error_message(run_service: RunService) -> None:
    run = run_service.start(automation_id=1)

    failed = run_service.fail(run.id, "Credencial expirada")

    assert failed.status == RunStatus.FAILED
    assert failed.error_message == "Credencial expirada"


def test_finish_twice_raises_already_finished(run_service: RunService) -> None:
    run = run_service.start(automation_id=1)
    run_service.finish(run.id)

    with pytest.raises(RunAlreadyFinishedError):
        run_service.finish(run.id)


def test_finish_unknown_run_raises_not_found(run_service: RunService) -> None:
    with pytest.raises(RunNotFoundError):
        run_service.finish(99)
