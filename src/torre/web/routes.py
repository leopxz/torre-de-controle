from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, Form, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates
from pydantic import ValidationError

from torre.api.deps import (
    ApiKeyServiceDep,
    AutomationServiceDep,
    RunServiceDep,
    SessionDep,
    UserServiceDep,
)
from torre.exceptions import (
    AutomationNotFoundError,
    InvalidCredentialsError,
    InvalidOperatingWindowError,
)
from torre.models import Automation, User
from torre.repositories.dashboard import SqlAlchemyDashboardRepository
from torre.schemas import MAX_HEARTBEAT_MIN, ApiKeyCreate, AutomationUpdate, UserRole
from torre.security import create_access_token
from torre.services.api_keys import ApiKeyService
from torre.services.dashboard import DashboardService, compute_health, utc_now
from torre.settings import get_settings
from torre.web.formatters import (
    format_duration,
    format_hours,
    format_local_time,
    format_percent,
    format_run_duration,
    format_window,
    health_badge,
    run_status_badge,
)

BASE_DIR = Path(__file__).resolve().parent.parent
templates = Jinja2Templates(directory=BASE_DIR / "templates")

# Filtros: funções Python usadas nos templates com "|", por exemplo {{ segundos | duracao }}.
templates.env.filters["duracao"] = format_duration
templates.env.filters["duracao_execucao"] = format_run_duration
templates.env.filters["horas"] = format_hours
templates.env.filters["porcentagem"] = format_percent
templates.env.filters["hora_local"] = format_local_time
templates.env.filters["selo_saude"] = health_badge
templates.env.filters["selo_execucao"] = run_status_badge
templates.env.filters["janela"] = format_window
templates.env.globals["pode_editar"] = lambda usuario: pode_editar(usuario)

# include_in_schema=False: as páginas HTML não aparecem no Swagger, que é só da API.
router = APIRouter(include_in_schema=False)

COOKIE_SESSAO = "torre_sessao"
LIMITE_EXECUCOES_DETALHE = 20
ERRO_EDICAO = (
    f"Confira os campos: o intervalo vai de 1 a {MAX_HEARTBEAT_MIN} min (8 dias), "
    "a economia de 0 a 1440 min e a descrição tem até 500 caracteres. "
    "Marque pelo menos um dia, e o fim da janela precisa vir depois do início "
    "(deixe o fim vazio para ir até a meia-noite)."
)


def usuario_logado(request: Request, service: UserServiceDep) -> User | None:
    """Lê o cookie de sessão e devolve quem está logado (ou None)."""
    token = request.cookies.get(COOKIE_SESSAO)
    if not token:
        return None
    return service.get_by_access_token(token)


def pode_editar(usuario: User | None) -> bool:
    """Só administradores alteram algo. Somente leitura vê o painel, sem os controles."""
    return usuario is not None and usuario.role == UserRole.ADMIN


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


def _somente_leitura_htmx() -> Response:
    """Um login somente leitura tentou alterar algo: nada muda.

    Os botões nem aparecem para ele; isto protege quem chamar a rota direto.
    """
    return Response("Seu login é somente leitura.", status_code=status.HTTP_403_FORBIDDEN)


def _render_chaves(
    request: Request,
    automation: Automation,
    service: ApiKeyService,
    *,
    nova_chave: str | None = None,
    erro: str | None = None,
) -> Response:
    """Devolve só a seção de chaves, que o HTMX troca na página."""
    resposta = templates.TemplateResponse(
        request,
        "partials/_chaves.html",
        {
            "automation": automation,
            "chaves": service.list_for_automation(automation.id),
            "nova_chave": nova_chave,
            "erro": erro,
        },
    )
    # A chave nova aparece uma única vez: o navegador não deve guardar esta resposta.
    resposta.headers["Cache-Control"] = "no-store"
    return resposta


def _valores_da_automacao(automation: Automation) -> dict[str, object]:
    """Os valores atuais, para preencher o formulário de configurações."""
    return {
        "intervalo": str(automation.heartbeat_interval_min),
        "dias": [str(day) for day in automation.active_days],
        "inicio": automation.window_start.strftime("%H:%M"),
        "fim": automation.window_end.strftime("%H:%M") if automation.window_end else "",
        "minutos": str(automation.minutes_saved_per_run),
        "descricao": automation.description or "",
        "ativa": automation.active,
    }


def _render_edicao(
    request: Request,
    automation: Automation,
    valores: dict[str, object],
    erro: str | None,
) -> Response:
    """Devolve só a seção de configurações (usado quando algum campo está errado)."""
    return templates.TemplateResponse(
        request,
        "partials/_edicao.html",
        {"automation": automation, "valores": valores, "erro_edicao": erro},
    )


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


# --- Página de uma automação ---


@router.get("/painel/automacoes/{automation_id}", response_class=HTMLResponse)
def automacao_detalhe(
    request: Request,
    automation_id: int,
    usuario: UsuarioLogadoDep,
    automations: AutomationServiceDep,
    runs: RunServiceDep,
    api_keys: ApiKeyServiceDep,
    salvo: bool = False,
) -> Response:
    if usuario is None:
        return _ir_para_login()
    try:
        automation = automations.get(automation_id)
    except AutomationNotFoundError:
        return templates.TemplateResponse(
            request,
            "nao_encontrada.html",
            {"usuario": usuario, "automation_id": automation_id},
            status_code=status.HTTP_404_NOT_FOUND,
        )

    # O banco devolve só as mais recentes: um robô que roda a cada 5 min junta milhares.
    execucoes = list(runs.list_for_automation(automation_id, LIMITE_EXECUCOES_DETALHE))
    ultima = execucoes[0] if execucoes else None
    return templates.TemplateResponse(
        request,
        "automacao.html",
        {
            "usuario": usuario,
            "automation": automation,
            "saude": compute_health(automation, ultima, utc_now()),
            "execucoes": execucoes,
            # Somente leitura não recebe nem os prefixos das chaves.
            "chaves": api_keys.list_for_automation(automation_id) if pode_editar(usuario) else [],
            "nova_chave": None,
            "erro": None,
            "valores": _valores_da_automacao(automation),
            "erro_edicao": None,
            "salvo": salvo,
        },
    )


@router.post("/painel/automacoes/{automation_id}/editar", response_class=HTMLResponse)
def automacao_editar(
    request: Request,
    automation_id: int,
    usuario: UsuarioLogadoDep,
    automations: AutomationServiceDep,
    intervalo: Annotated[str, Form()] = "",
    dias: Annotated[list[str] | None, Form()] = None,
    inicio: Annotated[str, Form()] = "",
    fim: Annotated[str, Form()] = "",
    minutos: Annotated[str, Form()] = "",
    descricao: Annotated[str, Form()] = "",
    ativa: Annotated[str | None, Form()] = None,
) -> Response:
    if usuario is None:
        return _sessao_expirada_htmx()
    if not pode_editar(usuario):
        return _somente_leitura_htmx()
    automation = automations.get(automation_id)
    # Checkbox desmarcado não é enviado pelo navegador: ausente = desmarcado.
    dias_marcados = dias or []
    valores: dict[str, object] = {
        "intervalo": intervalo,
        "dias": dias_marcados,
        "inicio": inicio,
        "fim": fim,
        "minutos": minutos,
        "descricao": descricao,
        "ativa": ativa is not None,
    }
    try:
        # O mesmo schema do PATCH da API valida os campos: a regra fica num lugar só.
        dados = AutomationUpdate.model_validate(
            {
                "description": descricao.strip() or None,
                "heartbeat_interval_min": intervalo,
                "active_days": dias_marcados,
                "window_start": inicio.strip() or "00:00",
                # Fim vazio = até a meia-noite.
                "window_end": fim.strip() or None,
                "minutes_saved_per_run": minutos,
                "active": ativa is not None,
            }
        )
    except ValidationError:
        # 200 com a mensagem: o HTMX não troca o conteúdo quando a resposta é um erro.
        return _render_edicao(request, automation, valores, ERRO_EDICAO)

    try:
        automations.update(automation_id, dados)
    except InvalidOperatingWindowError:
        return _render_edicao(request, automation, valores, ERRO_EDICAO)
    # Deu certo: recarrega a página inteira, porque o selo de saúde pode ter mudado.
    return Response(headers={"HX-Redirect": f"/painel/automacoes/{automation_id}?salvo=1"})


@router.post("/painel/automacoes/{automation_id}/chaves", response_class=HTMLResponse)
def chave_gerar(
    request: Request,
    automation_id: int,
    usuario: UsuarioLogadoDep,
    nome: Annotated[str, Form()],
    automations: AutomationServiceDep,
    api_keys: ApiKeyServiceDep,
) -> Response:
    if usuario is None:
        return _sessao_expirada_htmx()
    if not pode_editar(usuario):
        return _somente_leitura_htmx()
    automation = automations.get(automation_id)
    try:
        # O schema da API valida o nome (de 3 a 100 caracteres): a regra fica num lugar só.
        dados = ApiKeyCreate(name=nome.strip())
    except ValidationError:
        # 200, e não 422: o HTMX não troca o conteúdo quando a resposta é um erro.
        return _render_chaves(
            request,
            automation,
            api_keys,
            erro="O nome da chave precisa ter de 3 a 100 caracteres.",
        )
    _, chave_crua = api_keys.create(automation_id, dados.name)
    return _render_chaves(request, automation, api_keys, nova_chave=chave_crua)


@router.post(
    "/painel/automacoes/{automation_id}/chaves/{api_key_id}/revogar",
    response_class=HTMLResponse,
)
def chave_revogar(
    request: Request,
    automation_id: int,
    api_key_id: int,
    usuario: UsuarioLogadoDep,
    automations: AutomationServiceDep,
    api_keys: ApiKeyServiceDep,
) -> Response:
    if usuario is None:
        return _sessao_expirada_htmx()
    if not pode_editar(usuario):
        return _somente_leitura_htmx()
    automation = automations.get(automation_id)
    api_keys.revoke(api_key_id)
    return _render_chaves(request, automation, api_keys)
