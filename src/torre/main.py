from fastapi import FastAPI

from torre.api import api_keys, auth, automations, health, runs
from torre.api.errors import register_exception_handlers

app = FastAPI(title="Torre de Controle")

app.include_router(health.router)
app.include_router(auth.router)
app.include_router(automations.router)
app.include_router(api_keys.router)
app.include_router(runs.router)
register_exception_handlers(app)
