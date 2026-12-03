from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

BASE_DIR = Path(__file__).resolve().parent.parent
templates = Jinja2Templates(directory=BASE_DIR / "templates")

# include_in_schema=False: as páginas HTML não aparecem no Swagger, que é só da API.
router = APIRouter(include_in_schema=False)


@router.get("/painel", response_class=HTMLResponse)
def painel(request: Request) -> HTMLResponse:
    """A página inteira do painel."""
    return templates.TemplateResponse(request, "painel.html", {"titulo": "Visão geral"})


@router.get("/painel/status", response_class=HTMLResponse)
def status_parcial(request: Request) -> HTMLResponse:
    """Só um pedaço de HTML, que o HTMX coloca dentro da página."""
    agora = datetime.now(ZoneInfo("America/Sao_Paulo"))
    return templates.TemplateResponse(
        request, "partials/_status.html", {"hora": agora.strftime("%H:%M:%S")}
    )
