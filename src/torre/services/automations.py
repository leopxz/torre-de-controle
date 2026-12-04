from collections.abc import Sequence

from torre.exceptions import AutomationNameConflictError, AutomationNotFoundError
from torre.models import Automation
from torre.repositories.automations import AutomationRepository
from torre.schemas import AutomationCreate, AutomationUpdate


class AutomationService:
    """Regras de negócio das automações."""

    def __init__(self, repository: AutomationRepository) -> None:
        self._repository = repository

    def create(self, data: AutomationCreate) -> Automation:
        if self._repository.get_by_name(data.name) is not None:
            raise AutomationNameConflictError(data.name)
        automation = Automation(**data.model_dump(mode="json"))
        return self._repository.add(automation)

    def get(self, automation_id: int) -> Automation:
        automation = self._repository.get(automation_id)
        if automation is None:
            raise AutomationNotFoundError(automation_id)
        return automation

    def list_all(self) -> Sequence[Automation]:
        return self._repository.list_all()

    def update(self, automation_id: int, data: AutomationUpdate) -> Automation:
        """Altera só os campos que vieram na requisição."""
        automation = self.get(automation_id)
        for field, value in data.model_dump(exclude_unset=True).items():
            setattr(automation, field, value)
        return self._repository.save(automation)

    def delete(self, automation_id: int) -> None:
        automation = self.get(automation_id)
        self._repository.delete(automation)
