from fastapi import FastAPI

from torre.api import automations, health
from torre.api.errors import register_exception_handlers

app = FastAPI(title="Torre de Controle")

app.include_router(health.router)
app.include_router(automations.router)
register_exception_handlers(app)
