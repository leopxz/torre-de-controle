from typing import Annotated

from fastapi import Depends
from sqlalchemy.orm import Session

from torre.db import get_session
from torre.repositories.automations import SqlAlchemyAutomationRepository
from torre.repositories.runs import SqlAlchemyRunRepository
from torre.services.automations import AutomationService
from torre.services.runs import RunService

SessionDep = Annotated[Session, Depends(get_session)]


def get_automation_service(session: SessionDep) -> AutomationService:
    """Monta o service de automações com o repositório real."""
    return AutomationService(SqlAlchemyAutomationRepository(session))


def get_run_service(session: SessionDep) -> RunService:
    """Monta o service de execuções com os repositórios reais."""
    return RunService(
        runs=SqlAlchemyRunRepository(session),
        automations=SqlAlchemyAutomationRepository(session),
    )


AutomationServiceDep = Annotated[AutomationService, Depends(get_automation_service)]
RunServiceDep = Annotated[RunService, Depends(get_run_service)]
