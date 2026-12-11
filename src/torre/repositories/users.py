from typing import Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session

from torre.models import User


class UserRepository(Protocol):
    """Contrato do armazenamento de usuários."""

    def add(self, user: User) -> User: ...

    def get(self, user_id: int) -> User | None: ...

    def get_by_email(self, email: str) -> User | None: ...

    def save(self, user: User) -> User: ...


class SqlAlchemyUserRepository:
    """Implementação com SQLAlchemy."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, user: User) -> User:
        self._session.add(user)
        self._session.commit()
        self._session.refresh(user)
        return user

    def get(self, user_id: int) -> User | None:
        return self._session.get(User, user_id)

    def get_by_email(self, email: str) -> User | None:
        return self._session.scalars(select(User).where(User.email == email)).first()

    def save(self, user: User) -> User:
        self._session.commit()
        self._session.refresh(user)
        return user
