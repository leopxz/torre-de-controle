from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from torre.db import get_session
from torre.models import User
from torre.repositories.automations import SqlAlchemyAutomationRepository
from torre.repositories.runs import SqlAlchemyRunRepository
from torre.repositories.users import SqlAlchemyUserRepository
from torre.security import decode_access_token
from torre.services.automations import AutomationService
from torre.services.runs import RunService
from torre.services.users import UserService

SessionDep = Annotated[Session, Depends(get_session)]

# Diz ao FastAPI (e ao Swagger) que o token vem do cabeçalho "Authorization: Bearer ...",
# e que ele é obtido na rota /auth/token.
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/token")


def get_automation_service(session: SessionDep) -> AutomationService:
    """Monta o service de automações com o repositório real."""
    return AutomationService(SqlAlchemyAutomationRepository(session))


def get_run_service(session: SessionDep) -> RunService:
    """Monta o service de execuções com os repositórios reais."""
    return RunService(
        runs=SqlAlchemyRunRepository(session),
        automations=SqlAlchemyAutomationRepository(session),
    )


def get_user_service(session: SessionDep) -> UserService:
    """Monta o service de usuários com o repositório real."""
    return UserService(SqlAlchemyUserRepository(session))


def get_current_user(token: Annotated[str, Depends(oauth2_scheme)], session: SessionDep) -> User:
    """Descobre quem está fazendo a requisição, a partir do token."""
    unauthorized = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    subject = decode_access_token(token)
    if subject is None or not subject.isdigit():
        raise unauthorized
    user = SqlAlchemyUserRepository(session).get(int(subject))
    if user is None or not user.is_active:
        raise unauthorized
    return user


AutomationServiceDep = Annotated[AutomationService, Depends(get_automation_service)]
RunServiceDep = Annotated[RunService, Depends(get_run_service)]
UserServiceDep = Annotated[UserService, Depends(get_user_service)]
CurrentUserDep = Annotated[User, Depends(get_current_user)]
