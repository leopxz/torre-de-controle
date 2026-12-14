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


class InvalidOperatingWindowError(TorreError):
    """A janela de operação ficaria inválida (o fim antes do início)."""

    def __init__(self, message: str) -> None:
        super().__init__(message)


class RunNotFoundError(TorreError):
    """A execução procurada não existe."""

    def __init__(self, run_id: int) -> None:
        super().__init__(f"Run {run_id} not found")
        self.run_id = run_id


class RunAlreadyFinishedError(TorreError):
    """A execução já terminou e não pode mudar de estado."""

    def __init__(self, run_id: int, status: str) -> None:
        super().__init__(f"Run {run_id} already finished with status '{status}'")
        self.run_id = run_id
        self.status = status


class UserEmailConflictError(TorreError):
    """Já existe um usuário com esse e-mail."""

    def __init__(self, email: str) -> None:
        super().__init__(f"User with email '{email}' already exists")
        self.email = email


class UserNotFoundError(TorreError):
    """Não existe usuário com esse e-mail."""

    def __init__(self, email: str) -> None:
        super().__init__(f"User with email '{email}' not found")
        self.email = email


class InvalidCredentialsError(TorreError):
    """E-mail ou senha incorretos."""

    def __init__(self) -> None:
        super().__init__("Incorrect email or password")


class ApiKeyNotFoundError(TorreError):
    """A chave procurada não existe."""

    def __init__(self, api_key_id: int) -> None:
        super().__init__(f"API key {api_key_id} not found")
        self.api_key_id = api_key_id


class InvalidApiKeyError(TorreError):
    """A chave enviada não existe ou foi revogada."""

    def __init__(self) -> None:
        super().__init__("Invalid or revoked API key")


class ForbiddenError(TorreError):
    """Quem chamou foi identificado, mas não pode fazer esta ação."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
