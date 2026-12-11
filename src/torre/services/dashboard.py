from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from zoneinfo import ZoneInfo

from torre.models import Automation, Run
from torre.repositories.dashboard import DashboardRepository
from torre.schemas import RunStatus

LOCAL_TZ = ZoneInfo("America/Sao_Paulo")

# Janela do indicador de horas economizadas "nos últimos 30 dias".
SAVINGS_WINDOW = timedelta(days=30)

# datetime.weekday(): segunda = 0 ... sexta = 4, sábado = 5, domingo = 6.
SATURDAY = 5


class Health(StrEnum):
    """Saúde de uma automação, calculada a partir da última execução."""

    OK = "ok"
    LATE = "late"
    FAILING = "failing"
    NEVER_RAN = "never_ran"
    INACTIVE = "inactive"


@dataclass(frozen=True)
class Kpis:
    runs_today: int
    failures_today: int
    success_rate: float | None  # None quando ainda não há execução finalizada hoje
    avg_duration_seconds: float | None
    active_automations: int
    hours_saved_today: float
    hours_saved_30d: float


@dataclass(frozen=True)
class AutomationStatus:
    automation: Automation
    last_run: Run | None
    health: Health


@dataclass(frozen=True)
class RecentRun:
    run: Run
    automation_name: str
    duration_seconds: float | None


@dataclass(frozen=True)
class DashboardOverview:
    kpis: Kpis
    automations: list[AutomationStatus]
    recent_runs: list[RecentRun]
    generated_at: datetime


def utc_now() -> datetime:
    return datetime.now(UTC)


def start_of_local_day(now: datetime) -> datetime:
    """Meia-noite de hoje no horário de Brasília (e não no UTC do servidor)."""
    return now.astimezone(LOCAL_TZ).replace(hour=0, minute=0, second=0, microsecond=0)


def duration_seconds(run: Run) -> float | None:
    if run.finished_at is None:
        return None
    return (run.finished_at - run.started_at).total_seconds()


def hours_saved(runs: list[Run], minutes_by_automation: dict[int, int]) -> float:
    """Só as execuções com sucesso economizam trabalho manual."""
    minutes = sum(
        minutes_by_automation.get(run.automation_id, 0)
        for run in runs
        if run.status == RunStatus.SUCCEEDED
    )
    return minutes / 60


def next_run_deadline(automation: Automation, last_run: Run) -> datetime:
    """Até quando a próxima execução pode começar sem a automação ser considerada atrasada.

    Com weekdays_only, um prazo que cairia no sábado ou no domingo (no horário de Brasília)
    passa para segunda-feira, no mesmo horário. Feriados não entram na conta.
    """
    deadline = last_run.started_at + timedelta(minutes=automation.heartbeat_interval_min)
    if automation.weekdays_only:
        while deadline.astimezone(LOCAL_TZ).weekday() >= SATURDAY:
            deadline += timedelta(days=1)
    return deadline


def compute_health(automation: Automation, last_run: Run | None, now: datetime) -> Health:
    """Regras de saúde, conferidas nesta ordem."""
    if not automation.active:
        return Health.INACTIVE
    if last_run is None:
        return Health.NEVER_RAN
    if last_run.status == RunStatus.FAILED:
        return Health.FAILING
    if now > next_run_deadline(automation, last_run):
        return Health.LATE
    return Health.OK


class DashboardService:
    """Monta a visão geral do painel: indicadores, saúde e execuções recentes."""

    RECENT_RUNS_LIMIT = 10

    def __init__(
        self, repository: DashboardRepository, clock: Callable[[], datetime] = utc_now
    ) -> None:
        self._repository = repository
        self._clock = clock

    def overview(self) -> DashboardOverview:
        now = self._clock()
        automations = self._repository.list_automations()
        last_runs = self._repository.last_run_by_automation()

        statuses = []
        for automation in automations:
            last_run = last_runs.get(automation.id)
            health = compute_health(automation, last_run, now)
            statuses.append(AutomationStatus(automation, last_run, health))

        names = {automation.id: automation.name for automation in automations}
        recent = [
            RecentRun(
                run, names.get(run.automation_id, f"#{run.automation_id}"), duration_seconds(run)
            )
            for run in self._repository.list_recent_runs(self.RECENT_RUNS_LIMIT)
        ]

        return DashboardOverview(
            kpis=self._kpis(now, automations),
            automations=statuses,
            recent_runs=recent,
            generated_at=now,
        )

    def _kpis(self, now: datetime, automations: list[Automation]) -> Kpis:
        # Uma consulta só, para os 30 dias. As de hoje são filtradas aqui, em memória.
        runs_30d = self._repository.list_runs_started_since(now - SAVINGS_WINDOW)
        today_start = start_of_local_day(now)
        runs = [run for run in runs_30d if run.started_at >= today_start]

        succeeded = sum(1 for run in runs if run.status == RunStatus.SUCCEEDED)
        failed = sum(1 for run in runs if run.status == RunStatus.FAILED)
        finished = succeeded + failed
        durations = [d for run in runs if (d := duration_seconds(run)) is not None]
        minutes_by_automation = {
            automation.id: automation.minutes_saved_per_run for automation in automations
        }

        return Kpis(
            runs_today=len(runs),
            failures_today=failed,
            success_rate=succeeded / finished if finished else None,
            avg_duration_seconds=sum(durations) / len(durations) if durations else None,
            active_automations=sum(1 for automation in automations if automation.active),
            hours_saved_today=hours_saved(runs, minutes_by_automation),
            hours_saved_30d=hours_saved(runs_30d, minutes_by_automation),
        )
