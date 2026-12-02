from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class Platform(StrEnum):
    PYTHON = "python"
    N8N = "n8n"
    POWER_AUTOMATE = "power_automate"
    UIPATH = "uipath"
    AUTOMATION_ANYWHERE = "automation_anywhere"


class AutomationCreate(BaseModel):
    """O que o cliente envia para cadastrar uma automação."""

    name: str = Field(min_length=3, max_length=100, examples=["monitor-incidentes"])
    description: str | None = Field(default=None, max_length=500)
    platform: Platform
    heartbeat_interval_min: int = Field(
        ge=1,
        le=1440,
        description="De quantos em quantos minutos a automação deve dar sinal de vida",
    )


class AutomationRead(AutomationCreate):
    """O que a API devolve: os dados enviados + os gerados pelo sistema."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    active: bool
    created_at: datetime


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
