from datetime import datetime
from pathlib import Path
from typing import Annotated
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Form, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates

from torre.api.deps import UserServiceDep
from torre.exceptions import InvalidCredentialsError
from torre.models import User
from torre.security import create_access_token
from torre.settings import get_settings

BASE_DIR = Path(__file__).resolve().parent.parent
templates = Jinja2Templates(directory=BASE_DIR / "templates")

# include_in_schema=False: as páginas HTML não aparecem no Swagger, que é só da API.
router = APIRouter(include_in_schema=False)

COOKIE_SESSAO = "torre_sessao"


def usuario_logado(request: Request, service: UserServiceDep) -> User | None:
    """Lê o cookie de sessão e devolve quem está logado (ou None)."""
    token = request.cookies.get(COOKIE_SESSAO)
    if not token:
        return None
    return service.get_by_access_token(token)


UsuarioLogadoDep = Annotated[User | None, Depends(usuario_logado)]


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
def painel(request: Request, usuario: UsuarioLogadoDep) -> Response:
    """A página inteira do painel. Sem login, manda para /login."""
    if usuario is None:
        return _ir_para_login()
    return templates.TemplateResponse(
        request, "painel.html", {"titulo": "Visão geral", "usuario": usuario}
    )


@router.get("/painel/status", response_class=HTMLResponse)
def status_parcial(request: Request, usuario: UsuarioLogadoDep) -> Response:
    """Só um pedaço de HTML, que o HTMX coloca dentro da página."""
    if usuario is None:
        return _sessao_expirada_htmx()
    agora = datetime.now(ZoneInfo("America/Sao_Paulo"))
    return templates.TemplateResponse(
        request, "partials/_status.html", {"hora": agora.strftime("%H:%M:%S")}
    )
