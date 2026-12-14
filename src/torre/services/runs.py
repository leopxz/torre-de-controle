from collections.abc import Sequence
from datetime import UTC, datetime

from torre.exceptions import (
    AutomationNotFoundError,
    RunAlreadyFinishedError,
    RunNotFoundError,
)
from torre.models import Run
from torre.repositories.automations import AutomationRepository
from torre.repositories.runs import RunRepository
from torre.schemas import RunStatus


class RunService:
    """Regras de negócio das execuções."""

    def __init__(self, runs: RunRepository, automations: AutomationRepository) -> None:
        self._runs = runs
        self._automations = automations

    def start(self, automation_id: int) -> Run:
        self._ensure_automation_exists(automation_id)
        run = Run(automation_id=automation_id, status=RunStatus.RUNNING.value)
        return self._runs.add(run)

    def get(self, run_id: int) -> Run:
        run = self._runs.get(run_id)
        if run is None:
            raise RunNotFoundError(run_id)
        return run

    def finish(self, run_id: int) -> Run:
        run = self._get_running(run_id)
        run.status = RunStatus.SUCCEEDED.value
        run.finished_at = datetime.now(UTC)
        return self._runs.save(run)

    def fail(self, run_id: int, error_message: str) -> Run:
        run = self._get_running(run_id)
        run.status = RunStatus.FAILED.value
        run.finished_at = datetime.now(UTC)
        run.error_message = error_message
        return self._runs.save(run)

    def list_for_automation(self, automation_id: int, limit: int | None = None) -> Sequence[Run]:
        self._ensure_automation_exists(automation_id)
        return self._runs.list_by_automation(automation_id, limit)

    def _ensure_automation_exists(self, automation_id: int) -> None:
        if self._automations.get(automation_id) is None:
            raise AutomationNotFoundError(automation_id)

    def _get_running(self, run_id: int) -> Run:
        run = self.get(run_id)
        if run.status != RunStatus.RUNNING:
            raise RunAlreadyFinishedError(run_id, run.status)
        return run
