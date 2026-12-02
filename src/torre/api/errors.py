from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse

from torre.exceptions import AutomationNameConflictError, AutomationNotFoundError


def register_exception_handlers(app: FastAPI) -> None:
    """Traduz os erros do domínio para respostas HTTP, num lugar só."""

    @app.exception_handler(AutomationNotFoundError)
    async def automation_not_found(request: Request, exc: AutomationNotFoundError) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"detail": "Automation not found"},
        )

    @app.exception_handler(AutomationNameConflictError)
    async def automation_name_conflict(
        request: Request, exc: AutomationNameConflictError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_409_CONFLICT,
            content={"detail": str(exc)},
        )
