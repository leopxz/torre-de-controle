from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from torre.models import Automation, Incident
from torre.services.dashboard import LOCAL_TZ, Health, utc_now

PROBLEM_LABELS: dict[str, str] = {
    Health.LATE: "atrasada, sem sinal dentro do intervalo esperado",
    Health.FAILING: "falhando, a última execução terminou com erro",
}

RESOLVED_LABELS: dict[str, str] = {
    Health.LATE: "ficou atrasada",
    Health.FAILING: "ficou falhando",
}


class Notifier(Protocol):
    """Contrato de um canal de alerta (log, e-mail, Teams...). Quem implementa fica fora daqui."""

    def send(self, subject: str, body: str) -> None: ...


class AlertStore(Protocol):
    """O que os alertas precisam dos incidentes."""

    def list_pending_notifications(self) -> list[Incident]: ...

    def save(self, incident: Incident) -> Incident: ...


class AutomationDirectory(Protocol):
    """De onde vêm os nomes das automações. O repositório do painel já cumpre isso."""

    def list_automations(self) -> list[Automation]: ...


@dataclass(frozen=True)
class AlertDigest:
    """O que foi avisado numa rodada."""

    opened: list[Incident]
    closed: list[Incident]

    @property
    def sent(self) -> bool:
        return bool(self.opened or self.closed)


def _local(value: datetime) -> str:
    return value.astimezone(LOCAL_TZ).strftime("%d/%m %H:%M")


def _duration(start: datetime, end: datetime) -> str:
    """72 min → '1 h 12 min'; 12 min → '12 min'. Nunca menos de 1 min."""
    minutes = max(1, round((end - start).total_seconds() / 60))
    hours, minutes = divmod(minutes, 60)
    return f"{hours} h {minutes:02d} min" if hours else f"{minutes} min"


def _count(n: int, singular: str, plural: str) -> str:
    return f"{n} {singular if n == 1 else plural}"


def build_subject(opened: int, closed: int) -> str:
    """'[Torre] 2 problemas novos · 1 resolvido'."""
    partes = []
    if opened:
        partes.append(_count(opened, "problema novo", "problemas novos"))
    if closed:
        partes.append(_count(closed, "resolvido", "resolvidos"))
    return "[Torre] " + " · ".join(partes)


class AlertService:
    """Junta os incidentes pendentes de aviso e manda um único alerta por rodada."""

    def __init__(
        self,
        store: AlertStore,
        directory: AutomationDirectory,
        notifier: Notifier,
        panel_url: str,
        clock: Callable[[], datetime] = utc_now,
    ) -> None:
        self._store = store
        self._directory = directory
        self._notifier = notifier
        self._panel_url = panel_url.rstrip("/")
        self._clock = clock

    def notify_pending(self) -> AlertDigest:
        now = self._clock()
        to_open: list[Incident] = []
        to_close: list[Incident] = []

        for incident in self._store.list_pending_notifications():
            if incident.closed_at is None:
                to_open.append(incident)
            elif incident.notified_open_at is None:
                # Começou e acabou sem ninguém ter sido avisado do começo (o envio falhou):
                # avisar só o "resolvido" confundiria. Marca como tratado e segue.
                incident.notified_close_at = now
                self._store.save(incident)
            else:
                to_close.append(incident)

        if not to_open and not to_close:
            return AlertDigest(opened=[], closed=[])

        names = {
            automation.id: automation.name for automation in self._directory.list_automations()
        }
        subject = build_subject(len(to_open), len(to_close))
        self._notifier.send(subject, self._body(now, names, to_open, to_close))

        # Só marca DEPOIS do envio: se o envio falhar, tudo volta na próxima rodada.
        for incident in to_open:
            incident.notified_open_at = now
            self._store.save(incident)
        for incident in to_close:
            incident.notified_close_at = now
            self._store.save(incident)
        return AlertDigest(opened=to_open, closed=to_close)

    def _body(
        self,
        now: datetime,
        names: dict[int, str],
        to_open: list[Incident],
        to_close: list[Incident],
    ) -> str:
        def nome(incident: Incident) -> str:
            return names.get(incident.automation_id, f"automação #{incident.automation_id}")

        linhas = [f"Torre de Controle · alertas de {_local(now)}", ""]
        if to_open:
            linhas.append("PROBLEMAS NOVOS")
            for incident in to_open:
                problema = PROBLEM_LABELS.get(incident.kind, incident.kind)
                linhas.append(
                    f"- {nome(incident)}: {problema}. Detectado em {_local(incident.opened_at)}."
                )
            linhas.append("")
        if to_close:
            linhas.append("RESOLVIDOS")
            for incident in to_close:
                fim = incident.closed_at or now
                situacao = RESOLVED_LABELS.get(incident.kind, incident.kind)
                duracao = _duration(incident.opened_at, fim)
                linhas.append(
                    f"- {nome(incident)}: {situacao} por {duracao}. Resolvido em {_local(fim)}."
                )
            linhas.append("")
        linhas.append(f"Detalhes no painel: {self._panel_url}/painel")
        return "\n".join(linhas)
