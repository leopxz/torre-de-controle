class TorreError(Exception):
    """Erro base da Torre: toda regra de negócio violada herda daqui."""


class AutomationNotFoundError(TorreError):
    """A automação procurada não existe."""

    def __init__(self, automation_id: int) -> None:
        super().__init__(f"Automation {automation_id} not found")
        self.automation_id = automation_id


class AutomationNameConflictError(TorreError):
    """Já existe uma automação com esse nome."""

    def __init__(self, name: str) -> None:
        super().__init__(f"Automation named '{name}' already exists")
        self.name = name
