from datetime import datetime
from typing import Protocol

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from torre.models import Automation, Run


class DashboardRepository(Protocol):
    """Consultas só de leitura que alimentam o painel."""

    def list_automations(self) -> list[Automation]: ...

    def list_runs_started_since(self, since: datetime) -> list[Run]: ...

    def list_recent_runs(self, limit: int) -> list[Run]: ...

    def last_run_by_automation(self) -> dict[int, Run]: ...


class SqlAlchemyDashboardRepository:
    """Implementação do DashboardRepository com SQLAlchemy."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def list_automations(self) -> list[Automation]:
        stmt = select(Automation).order_by(Automation.name, Automation.id)
        return list(self._session.scalars(stmt))

    def list_runs_started_since(self, since: datetime) -> list[Run]:
        stmt = select(Run).where(Run.started_at >= since)
        return list(self._session.scalars(stmt))

    def list_recent_runs(self, limit: int) -> list[Run]:
        stmt = select(Run).order_by(Run.id.desc()).limit(limit)
        return list(self._session.scalars(stmt))

    def last_run_by_automation(self) -> dict[int, Run]:
        # Uma consulta só, sem N+1: o maior id de cada automação é a execução mais recente dela.
        latest_ids = select(func.max(Run.id)).group_by(Run.automation_id)
        stmt = select(Run).where(Run.id.in_(latest_ids))
        return {run.automation_id: run for run in self._session.scalars(stmt)}
