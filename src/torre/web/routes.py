from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, Form, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates

from torre.api.deps import SessionDep, UserServiceDep
from torre.exceptions import InvalidCredentialsError
from torre.models import User
from torre.repositories.dashboard import SqlAlchemyDashboardRepository
from torre.security import create_access_token
from torre.services.dashboard import DashboardService
from torre.settings import get_settings
from torre.web.formatters import (
    format_duration,
    format_local_time,
    format_percent,
    health_badge,
    run_status_badge,
)

BASE_DIR = Path(__file__).resolve().parent.parent
templates = Jinja2Templates(directory=BASE_DIR / "templates")

# Filtros: funções Python usadas nos templates com "|", por exemplo {{ segundos | duracao }}.
templates.env.filters["duracao"] = format_duration
templates.env.filters["porcentagem"] = format_percent
templates.env.filters["hora_local"] = format_local_time
templates.env.filters["selo_saude"] = health_badge
templates.env.filters["selo_execucao"] = run_status_badge

# include_in_schema=False: as páginas HTML não aparecem no Swagger, que é só da API.
router = APIRouter(include_in_schema=False)

COOKIE_SESSAO = "torre_sessao"


def usuario_logado(request: Request, service: UserServiceDep) -> User | None:
    """Lê o cookie de sessão e devolve quem está logado (ou None)."""
    token = request.cookies.get(COOKIE_SESSAO)
    if not token:
        return None
    return service.get_by_access_token(token)


def get_dashboard_service(session: SessionDep) -> DashboardService:
    """Monta o service do painel com o repositório real."""
    return DashboardService(SqlAlchemyDashboardRepository(session))


UsuarioLogadoDep = Annotated[User | None, Depends(usuario_logado)]
DashboardServiceDep = Annotated[DashboardService, Depends(get_dashboard_service)]


def _ir_para_login() -> RedirectResponse:
    return RedirectResponse("/login", status_code=status.HTTP_303_SEE_OTHER)


def _sessao_expirada_htmx() -> Response:
    """Para pedidos do HTMX: manda o navegador inteiro para a página de login."""
    return Response(headers={"HX-Redirect": "/login"})


# --- Login e logout ---


@router.get("/login", response_class=HTMLResponse)
def login_form(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(request, "login.html", {"erro": None})


@router.post("/login", response_class=HTMLResponse)
def login_enviar(
    request: Request,
    service: UserServiceDep,
    email: Annotated[str, Form()],
    senha: Annotated[str, Form()],
) -> Response:
    try:
        user = service.authenticate(email, senha)
    except InvalidCredentialsError:
        return templates.TemplateResponse(
            request,
            "login.html",
            {"erro": "E-mail ou senha incorretos.", "email": email},
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    settings = get_settings()
    resposta = RedirectResponse("/painel", status_code=status.HTTP_303_SEE_OTHER)
    resposta.set_cookie(
        COOKIE_SESSAO,
        create_access_token(str(user.id)),
        max_age=settings.access_token_expire_minutes * 60,
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
    )
    return resposta


@router.post("/logout")
def logout() -> RedirectResponse:
    resposta = _ir_para_login()
    resposta.delete_cookie(COOKIE_SESSAO)
    return resposta


# --- Painel ---


@router.get("/painel", response_class=HTMLResponse)
def painel(request: Request, usuario: UsuarioLogadoDep, service: DashboardServiceDep) -> Response:
    """A página inteira do painel, já com os dados. Sem login, manda para /login."""
    if usuario is None:
        return _ir_para_login()
    return templates.TemplateResponse(
        request,
        "painel.html",
        {"titulo": "Visão geral", "usuario": usuario, "visao": service.overview()},
    )


@router.get("/painel/dados", response_class=HTMLResponse)
def dados_parcial(
    request: Request, usuario: UsuarioLogadoDep, service: DashboardServiceDep
) -> Response:
    """Só o miolo do painel, que o HTMX busca de novo a cada 10 segundos."""
    if usuario is None:
        return _sessao_expirada_htmx()
    return templates.TemplateResponse(
        request, "partials/_dados.html", {"visao": service.overview()}
    )
