from typing import Protocol

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from torre.models import Incident


class IncidentRepository(Protocol):
    """Contrato: o que o vigia precisa para guardar os incidentes."""

    def list_open_by_automation(self) -> dict[int, Incident]: ...

    def add(self, incident: Incident) -> Incident: ...

    def save(self, incident: Incident) -> Incident: ...


class SqlAlchemyIncidentRepository:
    """Implementação com SQLAlchemy. Cumpre o contrato do vigia e o dos alertas."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def list_open_by_automation(self) -> dict[int, Incident]:
        """Os incidentes abertos, indexados pela automação (no máximo um por automação)."""
        stmt = select(Incident).where(Incident.closed_at.is_(None))
        return {incident.automation_id: incident for incident in self._session.scalars(stmt)}

    def list_pending_notifications(self) -> list[Incident]:
        """Abertos que ninguém avisou ainda, e encerrados cujo fim ninguém avisou ainda."""
        stmt = (
            select(Incident)
            .where(
                or_(
                    and_(Incident.closed_at.is_(None), Incident.notified_open_at.is_(None)),
                    and_(Incident.closed_at.is_not(None), Incident.notified_close_at.is_(None)),
                )
            )
            .order_by(Incident.id)
        )
        return list(self._session.scalars(stmt))

    def add(self, incident: Incident) -> Incident:
        self._session.add(incident)
        self._session.commit()
        self._session.refresh(incident)
        return incident

    def save(self, incident: Incident) -> Incident:
        self._session.commit()
        self._session.refresh(incident)
        return incident
