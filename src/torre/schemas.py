from datetime import datetime, time
from enum import StrEnum
from typing import Self

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator


class Platform(StrEnum):
    PYTHON = "python"
    N8N = "n8n"
    POWER_AUTOMATE = "power_automate"
    UIPATH = "uipath"
    AUTOMATION_ANYWHERE = "automation_anywhere"


# Maior intervalo esperado aceito: 8 dias. Um robô semanal roda a cada 7 dias
# (10080 min), mas nunca no mesmo segundo: precisa de folga além disso.
# Exemplo: semanal com 1 h de folga = 10080 + 60 = 10140.
MAX_HEARTBEAT_MIN = 11520

# Dias da janela de operação, como datetime.weekday(): segunda = 0 ... domingo = 6.
ALL_DAYS = [0, 1, 2, 3, 4, 5, 6]
WEEKDAYS = [0, 1, 2, 3, 4]


def normalize_days(days: list[int]) -> list[int]:
    """Confere os dias da janela e devolve sem repetição, em ordem: [5, 0, 0] → [0, 5]."""
    if not days:
        raise ValueError("at least one day is required")
    if any(day not in ALL_DAYS for day in days):
        raise ValueError("days go from 0 (monday) to 6 (sunday)")
    return sorted(set(days))


def check_window(start: time, end: time | None) -> None:
    """A janela não atravessa a meia-noite: o fim precisa vir depois do início."""
    if end is not None and end <= start:
        raise ValueError("window_end must be after window_start (or null for midnight)")


class AutomationCreate(BaseModel):
    """O que o cliente envia para cadastrar uma automação."""

    name: str = Field(min_length=3, max_length=100, examples=["monitor-incidentes"])
    description: str | None = Field(default=None, max_length=500)
    platform: Platform
    heartbeat_interval_min: int = Field(
        ge=1,
        le=MAX_HEARTBEAT_MIN,
        description="De quantos em quantos minutos a automação deve dar sinal de vida",
    )
    active_days: list[int] = Field(
        default_factory=lambda: list(ALL_DAYS),
        description="Dias em que a automação roda: 0 = segunda ... 6 = domingo",
        examples=[[0, 1, 2, 3, 4, 5]],
    )
    window_start: time = Field(
        default=time(0),
        description="Início da janela de operação (horário de Brasília)",
        examples=["07:00"],
    )
    window_end: time | None = Field(
        default=None,
        description="Fim da janela (horário de Brasília). Nulo = até a meia-noite",
        examples=[None],
    )
    minutes_saved_per_run: int = Field(
        default=0,
        ge=0,
        le=1440,
        description="Minutos de trabalho manual que cada execução com sucesso poupa",
    )

    @field_validator("active_days")
    @classmethod
    def _check_days(cls, value: list[int]) -> list[int]:
        return normalize_days(value)

    @model_validator(mode="after")
    def _check_window(self) -> Self:
        check_window(self.window_start, self.window_end)
        return self


class AutomationRead(AutomationCreate):
    """O que a API devolve: os dados enviados + os gerados pelo sistema."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    active: bool
    created_at: datetime


class AutomationUpdate(BaseModel):
    """Campos que podem mudar depois do cadastro. Só os campos enviados são alterados.

    Nome e plataforma ficam de fora: renomear exigiria checar duplicidade,
    e a plataforma quase nunca muda.
    """

    description: str | None = Field(default=None, max_length=500)
    heartbeat_interval_min: int | None = Field(default=None, ge=1, le=MAX_HEARTBEAT_MIN)
    active_days: list[int] | None = None
    window_start: time | None = None
    window_end: time | None = None
    minutes_saved_per_run: int | None = Field(default=None, ge=0, le=1440)
    active: bool | None = None

    @field_validator(
        "heartbeat_interval_min",
        "active_days",
        "window_start",
        "minutes_saved_per_run",
        "active",
        mode="before",
    )
    @classmethod
    def _reject_null(cls, value: object) -> object:
        # Não enviar o campo = "não mexa". Enviar null nestes campos não tem sentido:
        # as colunas não aceitam nulo. Só a descrição e o fim da janela aceitam null.
        if value is None:
            raise ValueError("this field cannot be null")
        return value

    @field_validator("active_days")
    @classmethod
    def _check_days(cls, value: list[int] | None) -> list[int] | None:
        return None if value is None else normalize_days(value)


class RunStatus(StrEnum):
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class RunFail(BaseModel):
    """O que o cliente envia ao registrar uma falha."""

    error_message: str = Field(min_length=1, max_length=2000)


class RunRead(BaseModel):
    """O que a API devolve sobre uma execução."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    automation_id: int
    status: RunStatus
    started_at: datetime
    finished_at: datetime | None
    error_message: str | None


class UserRole(StrEnum):
    """O que a pessoa pode fazer na Torre."""

    ADMIN = "admin"  # cadastra, edita, pausa, gera e revoga chaves
    VIEWER = "viewer"  # só consulta: painel e API de leitura


ROLE_LABELS = {UserRole.ADMIN: "administrador", UserRole.VIEWER: "somente leitura"}


class UserCreate(BaseModel):
    """Dados para cadastrar uma pessoa."""

    email: EmailStr
    full_name: str = Field(min_length=3, max_length=100)
    password: str = Field(min_length=8, max_length=128)
    role: UserRole = UserRole.ADMIN


class PasswordReset(BaseModel):
    """Senha nova, com as mesmas regras do cadastro."""

    password: str = Field(min_length=8, max_length=128)


class UserRead(BaseModel):
    """O que a API devolve sobre uma pessoa. Nunca inclui a senha nem o hash."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    email: EmailStr
    full_name: str
    role: UserRole
    is_active: bool
    created_at: datetime


class Token(BaseModel):
    """Resposta do login."""

    access_token: str
    token_type: str = "bearer"


class ApiKeyCreate(BaseModel):
    """Dados para gerar uma chave nova."""

    name: str = Field(min_length=3, max_length=100, examples=["vm2-agendador"])


class ApiKeyRead(BaseModel):
    """O que a API mostra sobre uma chave. Nunca inclui a chave nem o hash."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    automation_id: int
    name: str
    prefix: str
    created_at: datetime
    revoked_at: datetime | None


class ApiKeyCreated(ApiKeyRead):
    """Resposta da criação: a única vez em que a chave completa aparece."""

    key: str
