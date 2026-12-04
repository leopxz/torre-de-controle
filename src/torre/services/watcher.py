from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from torre.models import Automation, Incident, Run
from torre.repositories.incidents import IncidentRepository
from torre.services.dashboard import Health, compute_health, utc_now

# Só estes estados viram incidente. "Sem execuções" e "Inativa" não são problemas.
ALERTABLE = {Health.LATE, Health.FAILING}


class MonitoringSource(Protocol):
    """O que o vigia precisa saber das automações. O repositório do painel já cumpre isso."""

    def list_automations(self) -> list[Automation]: ...

    def last_run_by_automation(self) -> dict[int, Run]: ...


@dataclass(frozen=True)
class WatchResult:
    """O que mudou numa rodada do vigia."""

    opened: list[Incident]
    closed: list[Incident]


class WatcherService:
    """Confere a saúde de todas as automações e abre ou encerra incidentes."""

    def __init__(
        self,
        monitoring: MonitoringSource,
        incidents: IncidentRepository,
        clock: Callable[[], datetime] = utc_now,
    ) -> None:
        self._monitoring = monitoring
        self._incidents = incidents
        self._clock = clock

    def check(self) -> WatchResult:
        now = self._clock()
        open_by_automation = self._incidents.list_open_by_automation()
        last_runs = self._monitoring.last_run_by_automation()
        opened: list[Incident] = []
        closed: list[Incident] = []

        for automation in self._monitoring.list_automations():
            health = compute_health(automation, last_runs.get(automation.id), now)
            current = open_by_automation.get(automation.id)
            is_problem = health in ALERTABLE

            # Encerra o incidente aberto se o problema acabou, ou se virou outro problema.
            if current is not None and (not is_problem or current.kind != health):
                current.closed_at = now
                closed.append(self._incidents.save(current))
                current = None

            # Abre um incidente só se há problema e nenhum incidente aberto.
            if is_problem and current is None:
                incident = Incident(automation_id=automation.id, kind=health, opened_at=now)
                opened.append(self._incidents.add(incident))

        return WatchResult(opened=opened, closed=closed)
