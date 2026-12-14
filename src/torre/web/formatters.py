from datetime import datetime, time

from torre.models import Automation, Run
from torre.schemas import ALL_DAYS, RunStatus
from torre.services.dashboard import LOCAL_TZ, Health, duration_seconds

# (classe CSS, rótulo em português). As cores são semânticas: verde, âmbar e vermelho.
HEALTH_BADGES: dict[str, tuple[str, str]] = {
    Health.OK: ("ok", "Saudável"),
    Health.LATE: ("alerta", "Atrasada"),
    Health.FAILING: ("erro", "Falhando"),
    Health.NEVER_RAN: ("neutro", "Sem execuções"),
    Health.INACTIVE: ("neutro", "Inativa"),
}

# Abreviações dos dias, na ordem de datetime.weekday(): segunda = 0 ... domingo = 6.
DAY_NAMES = ["seg", "ter", "qua", "qui", "sex", "sáb", "dom"]

RUN_STATUS_BADGES: dict[str, tuple[str, str]] = {
    RunStatus.RUNNING: ("info", "Executando"),
    RunStatus.SUCCEEDED: ("ok", "Sucesso"),
    RunStatus.FAILED: ("erro", "Falhou"),
}


def format_duration(seconds: float | None) -> str:
    """42 → '42 s'; 65 → '1 min 05 s'; 3725 → '1 h 02 min'."""
    if seconds is None:
        return "—"
    total = round(seconds)
    if total < 60:
        return f"{total} s"
    minutes, secs = divmod(total, 60)
    if minutes < 60:
        return f"{minutes} min {secs:02d} s"
    hours, minutes = divmod(minutes, 60)
    return f"{hours} h {minutes:02d} min"


def format_run_duration(run: Run) -> str:
    """Duração de uma execução, já formatada. Em andamento → '—'."""
    return format_duration(duration_seconds(run))


def format_hours(hours: float) -> str:
    """0.75 → '45 min'; 1.0 → '1 h'; 1.5 → '1,5 h'; 112.4 → '112 h'."""
    if hours <= 0:
        return "0 h"
    minutes = round(hours * 60)
    if minutes < 60:
        return f"{minutes} min"
    if hours < 10:
        # Uma casa decimal, com vírgula, e sem o ",0" no final.
        texto = f"{hours:.1f}".rstrip("0").rstrip(".")
        return f"{texto.replace('.', ',')} h"
    return f"{hours:.0f} h"


def format_percent(value: float | None) -> str:
    """0.75 → '75%'."""
    if value is None:
        return "—"
    return f"{value * 100:.0f}%"


def format_local_time(value: datetime | None, fmt: str = "%d/%m %H:%M") -> str:
    """Converte do UTC (como fica no banco) para o horário de Brasília."""
    if value is None:
        return "—"
    return value.astimezone(LOCAL_TZ).strftime(fmt)


def health_badge(health: str) -> tuple[str, str]:
    return HEALTH_BADGES.get(health, ("neutro", health))


def run_status_badge(status: str) -> tuple[str, str]:
    return RUN_STATUS_BADGES.get(status, ("neutro", status))


def format_days(days: list[int]) -> str:
    """[0..6] → 'todos os dias'; [0..5] → 'seg a sáb'; [0, 2, 4] → 'seg, qua, sex'."""
    ordered = sorted(set(days))
    if ordered == ALL_DAYS:
        return "todos os dias"
    is_sequence = len(ordered) >= 3 and ordered == list(range(ordered[0], ordered[-1] + 1))
    if is_sequence:
        return f"{DAY_NAMES[ordered[0]]} a {DAY_NAMES[ordered[-1]]}"
    return ", ".join(DAY_NAMES[day] for day in ordered)


def format_window(automation: Automation) -> str:
    """A janela de operação em texto curto. Todos os dias, o dia inteiro → '' (nada a dizer).

    Exemplos: 'seg a sex'; 'seg a sáb, das 07:00 à meia-noite'; 'todos os dias, das 08:00 às 18:00'.
    """
    # "or": uma automação criada em memória (ainda não gravada) não tem os padrões do banco.
    days_list = automation.active_days or ALL_DAYS
    window_start = automation.window_start or time(0)
    whole_day = window_start == time(0) and automation.window_end is None
    if whole_day and sorted(set(days_list)) == ALL_DAYS:
        return ""
    days = format_days(days_list)
    if whole_day:
        return days
    start = window_start.strftime("%H:%M")
    end = (
        "à meia-noite"
        if automation.window_end is None
        else f"às {automation.window_end.strftime('%H:%M')}"
    )
    return f"{days}, das {start} {end}"
