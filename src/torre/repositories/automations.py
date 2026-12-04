from collections.abc import Sequence
from typing import Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session

from torre.models import Automation


class AutomationRepository(Protocol):
    """Contrato: o que a regra de negócio precisa do armazenamento, sem saber qual é."""

    def add(self, automation: Automation) -> Automation: ...

    def get(self, automation_id: int) -> Automation | None: ...

    def get_by_name(self, name: str) -> Automation | None: ...

    def list_all(self) -> Sequence[Automation]: ...

    def save(self, automation: Automation) -> Automation: ...

    def delete(self, automation: Automation) -> None: ...


class SqlAlchemyAutomationRepository:
    """Implementação com SQLAlchemy: funciona com PostgreSQL, SQL Server e outros."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, automation: Automation) -> Automation:
        self._session.add(automation)
        self._session.commit()
        self._session.refresh(automation)
        return automation

    def get(self, automation_id: int) -> Automation | None:
        return self._session.get(Automation, automation_id)

    def get_by_name(self, name: str) -> Automation | None:
        statement = select(Automation).where(Automation.name == name)
        return self._session.scalars(statement).first()

    def list_all(self) -> Sequence[Automation]:
        return self._session.scalars(select(Automation).order_by(Automation.id)).all()

    def save(self, automation: Automation) -> Automation:
        """Grava as alterações de uma automação que já existe."""
        self._session.commit()
        self._session.refresh(automation)
        return automation

    def delete(self, automation: Automation) -> None:
        self._session.delete(automation)
        self._session.commit()
