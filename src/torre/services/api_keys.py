from collections.abc import Sequence
from datetime import UTC, datetime

from torre.exceptions import (
    ApiKeyNotFoundError,
    AutomationNotFoundError,
    ForbiddenError,
    InvalidApiKeyError,
)
from torre.models import ApiKey
from torre.repositories.api_keys import ApiKeyRepository
from torre.repositories.automations import AutomationRepository
from torre.security import generate_api_key, hash_api_key


class ApiKeyService:
    """Regras das chaves de acesso dos robôs."""

    def __init__(self, api_keys: ApiKeyRepository, automations: AutomationRepository) -> None:
        self._api_keys = api_keys
        self._automations = automations

    def create(self, automation_id: int, name: str) -> tuple[ApiKey, str]:
        """Gera uma chave. Devolve o registro e a chave completa, que não é guardada."""
        self._ensure_automation_exists(automation_id)
        raw_key = generate_api_key()
        api_key = ApiKey(
            automation_id=automation_id,
            name=name,
            prefix=raw_key[:12],
            key_hash=hash_api_key(raw_key),
        )
        return self._api_keys.add(api_key), raw_key

    def list_for_automation(self, automation_id: int) -> Sequence[ApiKey]:
        self._ensure_automation_exists(automation_id)
        return self._api_keys.list_by_automation(automation_id)

    def revoke(self, api_key_id: int) -> ApiKey:
        """Revoga a chave. Revogar de novo não muda nada (operação idempotente)."""
        api_key = self._api_keys.get(api_key_id)
        if api_key is None:
            raise ApiKeyNotFoundError(api_key_id)
        if api_key.revoked_at is None:
            api_key.revoked_at = datetime.now(UTC)
            self._api_keys.save(api_key)
        return api_key

    def authenticate(self, raw_key: str) -> ApiKey:
        """Descobre de quem é a chave recebida. Falha se não existir ou estiver revogada."""
        api_key = self._api_keys.get_by_hash(hash_api_key(raw_key))
        if api_key is None or api_key.revoked_at is not None:
            raise InvalidApiKeyError()
        return api_key

    @staticmethod
    def ensure_can_act_on(api_key: ApiKey, automation_id: int) -> None:
        """A chave só pode agir sobre a automação à qual pertence."""
        if api_key.automation_id != automation_id:
            raise ForbiddenError(
                f"This API key belongs to automation {api_key.automation_id}, "
                f"not to automation {automation_id}"
            )

    def _ensure_automation_exists(self, automation_id: int) -> None:
        if self._automations.get(automation_id) is None:
            raise AutomationNotFoundError(automation_id)
