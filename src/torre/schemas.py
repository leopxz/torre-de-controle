from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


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
    weekdays_only: bool = Field(
        default=False,
        description="Se true, sábados e domingos não contam para o atraso",
    )
    minutes_saved_per_run: int = Field(
        default=0,
        ge=0,
        le=1440,
        description="Minutos de trabalho manual que cada execução com sucesso poupa",
    )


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
    weekdays_only: bool | None = None
    minutes_saved_per_run: int | None = Field(default=None, ge=0, le=1440)
    active: bool | None = None

    @field_validator("heartbeat_interval_min", "weekdays_only", "minutes_saved_per_run", "active")
    @classmethod
    def _reject_null(cls, value: object) -> object:
        # Não enviar o campo = "não mexa". Enviar null nestes campos não tem sentido:
        # as colunas não aceitam nulo. Só a descrição pode ser apagada com null.
        if value is None:
            raise ValueError("this field cannot be null")
        return value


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


class UserCreate(BaseModel):
    """Dados para cadastrar uma pessoa."""

    email: EmailStr
    full_name: str = Field(min_length=3, max_length=100)
    password: str = Field(min_length=8, max_length=128)


class PasswordReset(BaseModel):
    """Senha nova, com as mesmas regras do cadastro."""

    password: str = Field(min_length=8, max_length=128)


class UserRead(BaseModel):
    """O que a API devolve sobre uma pessoa. Nunca inclui a senha nem o hash."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    email: EmailStr
    full_name: str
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
