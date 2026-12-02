import pytest

from tests.fakes import FakeApiKeyRepository, FakeAutomationRepository
from torre.exceptions import AutomationNotFoundError, ForbiddenError, InvalidApiKeyError
from torre.models import Automation
from torre.security import hash_api_key
from torre.services.api_keys import ApiKeyService


@pytest.fixture
def service() -> ApiKeyService:
    automations = FakeAutomationRepository()
    automations.add(
        Automation(name="monitor-incidentes", platform="python", heartbeat_interval_min=10)
    )
    return ApiKeyService(api_keys=FakeApiKeyRepository(), automations=automations)


def test_create_returns_key_only_once_and_stores_hash(service: ApiKeyService) -> None:
    api_key, raw_key = service.create(automation_id=1, name="vm2-agendador")

    assert raw_key.startswith("torre_")
    assert api_key.key_hash == hash_api_key(raw_key)
    assert api_key.key_hash != raw_key
    assert api_key.prefix == raw_key[:12]


def test_create_for_unknown_automation_raises(service: ApiKeyService) -> None:
    with pytest.raises(AutomationNotFoundError):
        service.create(automation_id=99, name="vm2-agendador")


def test_authenticate_with_valid_key(service: ApiKeyService) -> None:
    api_key, raw_key = service.create(automation_id=1, name="vm2-agendador")

    assert service.authenticate(raw_key).id == api_key.id


def test_authenticate_with_unknown_key_raises(service: ApiKeyService) -> None:
    with pytest.raises(InvalidApiKeyError):
        service.authenticate("torre_chave-que-nao-existe")


def test_authenticate_with_revoked_key_raises(service: ApiKeyService) -> None:
    api_key, raw_key = service.create(automation_id=1, name="vm2-agendador")
    service.revoke(api_key.id)

    with pytest.raises(InvalidApiKeyError):
        service.authenticate(raw_key)


def test_revoke_twice_keeps_original_date(service: ApiKeyService) -> None:
    api_key, _ = service.create(automation_id=1, name="vm2-agendador")

    first = service.revoke(api_key.id).revoked_at
    second = service.revoke(api_key.id).revoked_at

    assert first is not None
    assert second == first


def test_key_cannot_act_on_another_automation(service: ApiKeyService) -> None:
    api_key, _ = service.create(automation_id=1, name="vm2-agendador")

    ApiKeyService.ensure_can_act_on(api_key, automation_id=1)  # a própria: permitido
    with pytest.raises(ForbiddenError):
        ApiKeyService.ensure_can_act_on(api_key, automation_id=2)
