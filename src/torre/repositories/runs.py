from collections.abc import Sequence
from typing import Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session

from torre.models import Run


class RunRepository(Protocol):
    """Contrato do armazenamento de execuções."""

    def add(self, run: Run) -> Run: ...

    def get(self, run_id: int) -> Run | None: ...

    def list_by_automation(self, automation_id: int, limit: int | None = None) -> Sequence[Run]: ...

    def save(self, run: Run) -> Run: ...


class SqlAlchemyRunRepository:
    """Implementação com SQLAlchemy."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, run: Run) -> Run:
        self._session.add(run)
        self._session.commit()
        self._session.refresh(run)
        return run

    def get(self, run_id: int) -> Run | None:
        return self._session.get(Run, run_id)

    def list_by_automation(self, automation_id: int, limit: int | None = None) -> Sequence[Run]:
        """As mais recentes primeiro. Com limit, o banco devolve só essas (e não todas)."""
        statement = select(Run).where(Run.automation_id == automation_id).order_by(Run.id.desc())
        if limit is not None:
            statement = statement.limit(limit)
        return self._session.scalars(statement).all()

    def save(self, run: Run) -> Run:
        self._session.commit()
        self._session.refresh(run)
        return run
