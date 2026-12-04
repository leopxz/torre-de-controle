from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.orm import Session

from torre.models import Automation, Incident
from torre.repositories.incidents import SqlAlchemyIncidentRepository
from torre.services.alerts import AlertService
from torre.services.dashboard import Health

# 17h em UTC = 14h em Brasília.
NOW = datetime(2026, 12, 4, 17, 0, tzinfo=UTC)


class FakeAlertStore:
    def __init__(self, incidents: list[Incident]) -> None:
        self.items = incidents

    def list_pending_notifications(self) -> list[Incident]:
        return [
            i
            for i in self.items
            if (i.closed_at is None and i.notified_open_at is None)
            or (i.closed_at is not None and i.notified_close_at is None)
        ]

    def save(self, incident: Incident) -> Incident:
        return incident


class FakeDirectory:
    def list_automations(self) -> list[Automation]:
        return [
            Automation(id=1, name="robo-relatorio", platform="python", heartbeat_interval_min=60),
            Automation(id=2, name="robo-notas", platform="uipath", heartbeat_interval_min=60),
        ]


class FakeNotifier:
    """Canal falso: guarda os alertas em vez de enviar."""

    def __init__(self) -> None:
        self.sent: list[tuple[str, str]] = []

    def send(self, subject: str, body: str) -> None:
        self.sent.append((subject, body))


class BrokenNotifier:
    """Canal que sempre falha, como um relay fora do ar."""

    def send(self, subject: str, body: str) -> None:
        raise ConnectionRefusedError("relay fictício fora do ar")


def _incident(
    id: int,
    automation_id: int,
    kind: str,
    opened_minutes_ago: int,
    closed_minutes_ago: int | None = None,
    notified_open: bool = False,
) -> Incident:
    return Incident(
        id=id,
        automation_id=automation_id,
        kind=kind,
        opened_at=NOW - timedelta(minutes=opened_minutes_ago),
        closed_at=(
            NOW - timedelta(minutes=closed_minutes_ago) if closed_minutes_ago is not None else None
        ),
        notified_open_at=NOW - timedelta(minutes=opened_minutes_ago) if notified_open else None,
        notified_close_at=None,
    )


def _service(incidents: list[Incident], notifier: FakeNotifier | BrokenNotifier) -> AlertService:
    return AlertService(
        store=FakeAlertStore(incidents),
        directory=FakeDirectory(),
        notifier=notifier,
        panel_url="http://torre.test",
        clock=lambda: NOW,
    )


def test_nothing_pending_sends_nothing() -> None:
    notifier = FakeNotifier()

    digest = _service([], notifier).notify_pending()

    assert notifier.sent == []
    assert digest.sent is False


def test_new_incidents_go_in_a_single_email() -> None:
    notifier = FakeNotifier()
    incidents = [
        _incident(1, 1, Health.LATE, opened_minutes_ago=1),
        _incident(2, 2, Health.FAILING, opened_minutes_ago=1),
    ]

    _service(incidents, notifier).notify_pending()

    assert len(notifier.sent) == 1
    subject, body = notifier.sent[0]
    assert subject == "[Torre] 2 problemas novos"
    assert "robo-relatorio: atrasada" in body
    assert "robo-notas: falhando" in body
    assert all(i.notified_open_at == NOW for i in incidents)


def test_already_notified_is_not_sent_again() -> None:
    notifier = FakeNotifier()
    service = _service([_incident(1, 1, Health.LATE, opened_minutes_ago=1)], notifier)

    service.notify_pending()
    service.notify_pending()

    assert len(notifier.sent) == 1


def test_resolution_email_shows_how_long_it_lasted() -> None:
    notifier = FakeNotifier()
    incident = _incident(
        1, 1, Health.LATE, opened_minutes_ago=72, closed_minutes_ago=2, notified_open=True
    )

    _service([incident], notifier).notify_pending()

    subject, body = notifier.sent[0]
    assert subject == "[Torre] 1 resolvido"
    assert "robo-relatorio: ficou atrasada por 1 h 10 min" in body
    assert incident.notified_close_at == NOW


def test_failed_send_is_retried_next_round() -> None:
    incident = _incident(1, 1, Health.FAILING, opened_minutes_ago=1)

    with pytest.raises(ConnectionRefusedError):
        _service([incident], BrokenNotifier()).notify_pending()
    assert incident.notified_open_at is None  # nada marcado: vai de novo

    notifier = FakeNotifier()
    _service([incident], notifier).notify_pending()
    assert len(notifier.sent) == 1


def test_incident_closed_before_any_alert_is_silent() -> None:
    notifier = FakeNotifier()
    incident = _incident(1, 1, Health.LATE, opened_minutes_ago=10, closed_minutes_ago=5)

    _service([incident], notifier).notify_pending()

    assert notifier.sent == []  # ninguém soube do começo: não faz sentido avisar o fim
    assert incident.notified_close_at == NOW  # e não volta nas próximas rodadas


def test_body_uses_brasilia_time_and_panel_link() -> None:
    notifier = FakeNotifier()

    _service([_incident(1, 1, Health.LATE, opened_minutes_ago=0)], notifier).notify_pending()

    _, body = notifier.sent[0]
    assert "alertas de 04/12 14:00" in body
    assert "Detalhes no painel: http://torre.test/painel" in body


def test_sql_pending_notifications(session: Session) -> None:
    robo_a = Automation(name="robo-a", platform="python", heartbeat_interval_min=60)
    robo_b = Automation(name="robo-b", platform="python", heartbeat_interval_min=60)
    session.add_all([robo_a, robo_b])
    session.commit()
    agora = datetime.now(UTC)
    pendente_abertura = Incident(automation_id=robo_a.id, kind=Health.LATE, opened_at=agora)
    ja_avisado = Incident(
        automation_id=robo_b.id, kind=Health.LATE, opened_at=agora, notified_open_at=agora
    )
    pendente_encerramento = Incident(
        automation_id=robo_b.id,
        kind=Health.FAILING,
        opened_at=agora - timedelta(hours=1),
        closed_at=agora - timedelta(minutes=30),
        notified_open_at=agora - timedelta(hours=1),
    )
    session.add_all([pendente_abertura, ja_avisado, pendente_encerramento])
    session.commit()

    pending = SqlAlchemyIncidentRepository(session).list_pending_notifications()

    assert {i.id for i in pending} == {pendente_abertura.id, pendente_encerramento.id}
