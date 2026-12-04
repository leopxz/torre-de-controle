from datetime import datetime

from torre.models import Run
from torre.schemas import RunStatus
from torre.services.dashboard import LOCAL_TZ, Health, duration_seconds

# (classe CSS, rótulo em português). As cores são semânticas: verde, âmbar e vermelho.
HEALTH_BADGES: dict[str, tuple[str, str]] = {
    Health.OK: ("ok", "Saudável"),
    Health.LATE: ("alerta", "Atrasada"),
    Health.FAILING: ("erro", "Falhando"),
    Health.NEVER_RAN: ("neutro", "Sem execuções"),
    Health.INACTIVE: ("neutro", "Inativa"),
}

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
