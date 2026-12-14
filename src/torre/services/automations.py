from collections.abc import Sequence

from torre.exceptions import (
    AutomationNameConflictError,
    AutomationNotFoundError,
    InvalidOperatingWindowError,
)
from torre.models import Automation
from torre.repositories.automations import AutomationRepository
from torre.schemas import AutomationCreate, AutomationUpdate, check_window


class AutomationService:
    """Regras de negócio das automações."""

    def __init__(self, repository: AutomationRepository) -> None:
        self._repository = repository

    def create(self, data: AutomationCreate) -> Automation:
        if self._repository.get_by_name(data.name) is not None:
            raise AutomationNameConflictError(data.name)
        # mode="python": os horários da janela continuam como time (e não viram texto).
        automation = Automation(**data.model_dump(mode="python"))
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
        changes = data.model_dump(exclude_unset=True)
        # A janela é conferida com os valores finais: quem manda só o fim compara com o
        # início que já está gravado. Confere antes de mexer no objeto.
        start = changes.get("window_start", automation.window_start)
        end = changes.get("window_end", automation.window_end)
        try:
            check_window(start, end)
        except ValueError as error:
            raise InvalidOperatingWindowError(str(error)) from error
        for field, value in changes.items():
            setattr(automation, field, value)
        return self._repository.save(automation)

    def delete(self, automation_id: int) -> None:
        automation = self.get(automation_id)
        self._repository.delete(automation)
