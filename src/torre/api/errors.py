from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse

from torre.exceptions import (
    ApiKeyNotFoundError,
    AutomationNameConflictError,
    AutomationNotFoundError,
    ForbiddenError,
    InvalidApiKeyError,
    InvalidCredentialsError,
    InvalidOperatingWindowError,
    RunAlreadyFinishedError,
    RunNotFoundError,
    TorreError,
    UserEmailConflictError,
)

# Cada erro do domínio e o status HTTP correspondente.
_STATUS_BY_ERROR: dict[type[TorreError], int] = {
    AutomationNotFoundError: status.HTTP_404_NOT_FOUND,
    RunNotFoundError: status.HTTP_404_NOT_FOUND,
    ApiKeyNotFoundError: status.HTTP_404_NOT_FOUND,
    AutomationNameConflictError: status.HTTP_409_CONFLICT,
    RunAlreadyFinishedError: status.HTTP_409_CONFLICT,
    UserEmailConflictError: status.HTTP_409_CONFLICT,
    InvalidCredentialsError: status.HTTP_401_UNAUTHORIZED,
    InvalidApiKeyError: status.HTTP_401_UNAUTHORIZED,
    ForbiddenError: status.HTTP_403_FORBIDDEN,
    InvalidOperatingWindowError: status.HTTP_422_UNPROCESSABLE_CONTENT,
}


def register_exception_handlers(app: FastAPI) -> None:
    """Traduz os erros do domínio para respostas HTTP, num lugar só."""

    @app.exception_handler(TorreError)
    async def handle_torre_error(request: Request, exc: TorreError) -> JSONResponse:
        status_code = _STATUS_BY_ERROR.get(type(exc), status.HTTP_400_BAD_REQUEST)
        # O cabeçalho "Bearer" só vale para o login de pessoas, não para API keys.
        headers = (
            {"WWW-Authenticate": "Bearer"} if isinstance(exc, InvalidCredentialsError) else None
        )
        return JSONResponse(
            status_code=status_code,
            content={"detail": str(exc)},
            headers=headers,
        )
