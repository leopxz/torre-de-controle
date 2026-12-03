from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from torre.api import api_keys, auth, automations, health, runs
from torre.api.errors import register_exception_handlers
from torre.web import routes as web_routes

app = FastAPI(title="Torre de Controle")

app.mount(
    "/static",
    StaticFiles(directory=Path(__file__).resolve().parent / "static"),
    name="static",
)

app.include_router(health.router)
app.include_router(auth.router)
app.include_router(automations.router)
app.include_router(api_keys.router)
app.include_router(runs.router)
app.include_router(web_routes.router)
register_exception_handlers(app)
