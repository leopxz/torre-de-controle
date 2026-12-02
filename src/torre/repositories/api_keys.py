from collections.abc import Sequence
from typing import Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session

from torre.models import ApiKey


class ApiKeyRepository(Protocol):
    """Contrato do armazenamento de chaves."""

    def add(self, api_key: ApiKey) -> ApiKey: ...

    def get(self, api_key_id: int) -> ApiKey | None: ...

    def get_by_hash(self, key_hash: str) -> ApiKey | None: ...

    def list_by_automation(self, automation_id: int) -> Sequence[ApiKey]: ...

    def save(self, api_key: ApiKey) -> ApiKey: ...


class SqlAlchemyApiKeyRepository:
    """Implementação com SQLAlchemy."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, api_key: ApiKey) -> ApiKey:
        self._session.add(api_key)
        self._session.commit()
        self._session.refresh(api_key)
        return api_key

    def get(self, api_key_id: int) -> ApiKey | None:
        return self._session.get(ApiKey, api_key_id)

    def get_by_hash(self, key_hash: str) -> ApiKey | None:
        statement = select(ApiKey).where(ApiKey.key_hash == key_hash)
        return self._session.scalars(statement).first()

    def list_by_automation(self, automation_id: int) -> Sequence[ApiKey]:
        statement = select(ApiKey).where(ApiKey.automation_id == automation_id).order_by(ApiKey.id)
        return self._session.scalars(statement).all()

    def save(self, api_key: ApiKey) -> ApiKey:
        self._session.commit()
        self._session.refresh(api_key)
        return api_key
