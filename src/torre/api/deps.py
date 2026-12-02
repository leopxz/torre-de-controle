from typing import Annotated

from fastapi import Depends
from sqlalchemy.orm import Session

from torre.db import get_session
from torre.repositories.automations import SqlAlchemyAutomationRepository
from torre.services.automations import AutomationService

SessionDep = Annotated[Session, Depends(get_session)]


def get_automation_service(session: SessionDep) -> AutomationService:
    """Monta o service com o repositório real, usando a sessão da requisição."""
    return AutomationService(SqlAlchemyAutomationRepository(session))


AutomationServiceDep = Annotated[AutomationService, Depends(get_automation_service)]
