from collections.abc import Sequence
from datetime import UTC, datetime

import pytest

from torre.exceptions import AutomationNameConflictError, AutomationNotFoundError
from torre.models import Automation
from torre.schemas import AutomationCreate, Platform
from torre.services.automations import AutomationService


class FakeAutomationRepository:
    """Repositório falso, em memória: cumpre o mesmo contrato, sem banco."""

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

    def delete(self, automation: Automation) -> None:
        del self.items[automation.id]


def _data(name: str = "monitor-incidentes") -> AutomationCreate:
    return AutomationCreate(name=name, platform=Platform.PYTHON, heartbeat_interval_min=10)


@pytest.fixture
def service() -> AutomationService:
    return AutomationService(FakeAutomationRepository())


def test_create_returns_automation_with_id(service: AutomationService) -> None:
    automation = service.create(_data())

    assert automation.id == 1
    assert automation.name == "monitor-incidentes"


def test_create_rejects_duplicate_name(service: AutomationService) -> None:
    service.create(_data("elogio-diario"))

    with pytest.raises(AutomationNameConflictError):
        service.create(_data("elogio-diario"))


def test_get_unknown_raises_not_found(service: AutomationService) -> None:
    with pytest.raises(AutomationNotFoundError):
        service.get(99)


def test_delete_removes_automation(service: AutomationService) -> None:
    automation = service.create(_data())

    service.delete(automation.id)

    with pytest.raises(AutomationNotFoundError):
        service.get(automation.id)


def test_delete_unknown_raises_not_found(service: AutomationService) -> None:
    with pytest.raises(AutomationNotFoundError):
        service.delete(99)
