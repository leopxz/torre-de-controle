from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import APIKeyHeader, OAuth2PasswordBearer
from sqlalchemy.orm import Session

from torre.db import get_session
from torre.exceptions import ForbiddenError, InvalidApiKeyError
from torre.models import ApiKey, User
from torre.repositories.api_keys import SqlAlchemyApiKeyRepository
from torre.repositories.automations import SqlAlchemyAutomationRepository
from torre.repositories.runs import SqlAlchemyRunRepository
from torre.repositories.users import SqlAlchemyUserRepository
from torre.schemas import UserRole
from torre.services.api_keys import ApiKeyService
from torre.services.automations import AutomationService
from torre.services.runs import RunService
from torre.services.users import UserService

SessionDep = Annotated[Session, Depends(get_session)]

# Pessoas: token JWT no cabeçalho "Authorization: Bearer ...", obtido em /auth/token.
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/token")

# Robôs: chave no cabeçalho "X-API-Key". O auto_error=False deixa a gente decidir a resposta.
api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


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


def get_api_key_service(session: SessionDep) -> ApiKeyService:
    """Monta o service de chaves com os repositórios reais."""
    return ApiKeyService(
        api_keys=SqlAlchemyApiKeyRepository(session),
        automations=SqlAlchemyAutomationRepository(session),
    )


AutomationServiceDep = Annotated[AutomationService, Depends(get_automation_service)]
RunServiceDep = Annotated[RunService, Depends(get_run_service)]
UserServiceDep = Annotated[UserService, Depends(get_user_service)]
ApiKeyServiceDep = Annotated[ApiKeyService, Depends(get_api_key_service)]


def get_current_user(
    token: Annotated[str, Depends(oauth2_scheme)], service: UserServiceDep
) -> User:
    """Descobre qual pessoa está fazendo a requisição, a partir do token."""
    user = service.get_by_access_token(token)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


def get_current_admin(user: Annotated[User, Depends(get_current_user)]) -> User:
    """Só deixa passar administradores. Um login somente leitura recebe 403."""
    if user.role != UserRole.ADMIN:
        raise ForbiddenError("This user is read-only")
    return user


def get_current_api_key(
    raw_key: Annotated[str | None, Depends(api_key_header)],
    service: ApiKeyServiceDep,
) -> ApiKey:
    """Descobre qual robô está fazendo a requisição, a partir da chave."""
    if not raw_key:
        raise InvalidApiKeyError()
    return service.authenticate(raw_key)


CurrentUserDep = Annotated[User, Depends(get_current_user)]
CurrentAdminDep = Annotated[User, Depends(get_current_admin)]
CurrentApiKeyDep = Annotated[ApiKey, Depends(get_current_api_key)]
