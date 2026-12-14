from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from enum import StrEnum
from zoneinfo import ZoneInfo

from torre.models import Automation, Run
from torre.repositories.dashboard import DashboardRepository
from torre.schemas import ALL_DAYS, RunStatus

LOCAL_TZ = ZoneInfo("America/Sao_Paulo")

# Janela do indicador de horas economizadas "nos últimos 30 dias".
SAVINGS_WINDOW = timedelta(days=30)

ONE_DAY = timedelta(days=1)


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


def _active_days(automation: Automation) -> list[int]:
    # Uma automação criada em memória (ainda não gravada) não tem os padrões do banco.
    return automation.active_days or ALL_DAYS


def _window_on(automation: Automation, day: date) -> tuple[datetime, datetime]:
    """Início e fim da janela de operação num dia, no horário de Brasília."""
    start = datetime.combine(day, automation.window_start or time(0), tzinfo=LOCAL_TZ)
    if automation.window_end is None:
        end = datetime.combine(day + ONE_DAY, time(0), tzinfo=LOCAL_TZ)  # meia-noite
    else:
        end = datetime.combine(day, automation.window_end, tzinfo=LOCAL_TZ)
    return start, end


def _window_minutes_per_week(automation: Automation) -> timedelta:
    """Quanto tempo de janela existe numa semana inteira."""
    any_day = date(2026, 1, 5)  # uma segunda qualquer: o tamanho da janela é igual todo dia
    start, end = _window_on(automation, any_day)
    return (end - start) * len(set(_active_days(automation)))


def next_run_deadline(automation: Automation, last_run: Run) -> datetime:
    """Até quando a próxima execução pode começar sem a automação ser considerada atrasada.

    O intervalo só conta o tempo DENTRO da janela de operação (dias e horários, no horário de
    Brasília). Fora dela, o relógio fica parado. Exemplos:

    - Diário, seg a sex, o dia inteiro, 25 h: rodou sexta às 10h → prazo segunda às 11h
      (o sábado e o domingo não contam).
    - A cada 5 min, seg a sáb das 07h à meia-noite, 15 min: rodou sábado às 23h55 →
      prazo segunda às 07h10 (5 min de sábado + 10 min de segunda).

    Feriados não entram na conta.
    """
    remaining = timedelta(minutes=automation.heartbeat_interval_min)
    cursor = last_run.started_at.astimezone(LOCAL_TZ)
    day = cursor.date()
    first_day = day
    weekly = _window_minutes_per_week(automation)
    if weekly <= timedelta(0):
        # Janela vazia não passa na validação; se aparecer no banco, conta o tempo corrido.
        return last_run.started_at + remaining

    while True:
        # Depois da primeira semana, cada semana inteira tem o mesmo tempo de janela:
        # pula as semanas completas de uma vez, em vez de andar dia a dia.
        if day == first_day + 7 * ONE_DAY and remaining > weekly:
            whole_weeks = (remaining - timedelta(microseconds=1)) // weekly
            remaining -= weekly * whole_weeks
            day += 7 * ONE_DAY * whole_weeks

        if day.weekday() in _active_days(automation):
            start, end = _window_on(automation, day)
            begin = max(cursor, start)
            if begin < end:
                available = end - begin
                if remaining <= available:
                    return (begin + remaining).astimezone(UTC)
                remaining -= available
        day += ONE_DAY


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
