"""Repositórios falsos, em memória, para testar os services sem banco."""

from collections.abc import Sequence
from datetime import UTC, datetime

from torre.models import ApiKey, Automation


class FakeAutomationRepository:
    """Repositório falso de automações."""

    def __init__(self) -> None:
        self.items: dict[int, Automation] = {}
        self._next_id = 1

    def add(self, automation: Automation) -> Automation:
        automation.id = self._next_id
        automation.active = True
        automation.created_at = datetime.now(UTC)
        self.items[automation.id] = automation
        self._next_id += 1
        return automation

    def get(self, automation_id: int) -> Automation | None:
        return self.items.get(automation_id)

    def get_by_name(self, name: str) -> Automation | None:
        return next((a for a in self.items.values() if a.name == name), None)

    def list_all(self) -> Sequence[Automation]:
        return list(self.items.values())

    def save(self, automation: Automation) -> Automation:
        # Em memória, o objeto já foi alterado: não há nada a gravar.
        return automation

    def delete(self, automation: Automation) -> None:
        del self.items[automation.id]


class FakeApiKeyRepository:
    """Repositório falso de chaves."""

    def __init__(self) -> None:
        self.items: dict[int, ApiKey] = {}
        self._next_id = 1

    def add(self, api_key: ApiKey) -> ApiKey:
        api_key.id = self._next_id
        api_key.created_at = datetime.now(UTC)
        self.items[api_key.id] = api_key
        self._next_id += 1
        return api_key

    def get(self, api_key_id: int) -> ApiKey | None:
        return self.items.get(api_key_id)

    def get_by_hash(self, key_hash: str) -> ApiKey | None:
        return next((k for k in self.items.values() if k.key_hash == key_hash), None)

    def list_by_automation(self, automation_id: int) -> Sequence[ApiKey]:
        return [k for k in self.items.values() if k.automation_id == automation_id]

    def save(self, api_key: ApiKey) -> ApiKey:
        return api_key
