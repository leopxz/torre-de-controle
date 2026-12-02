from datetime import UTC, datetime
from itertools import count

from fastapi import FastAPI, HTTPException, status

from torre.schemas import AutomationCreate, AutomationRead

app = FastAPI(title="Torre de Controle")

# Armazenamento em memória: temporário, some quando o servidor reinicia.
# Na semana 3 isso vira PostgreSQL.
_automations: dict[int, AutomationRead] = {}
_ids = count(start=1)


@app.get("/health", summary="Verifica se a API está no ar", tags=["sistema"])
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post(
    "/automations",
    status_code=status.HTTP_201_CREATED,
    summary="Cadastra uma automação",
    tags=["automations"],
)
def create_automation(payload: AutomationCreate) -> AutomationRead:
    automation = AutomationRead(
        id=next(_ids),
        active=True,
        created_at=datetime.now(UTC),
        **payload.model_dump(),
    )
    _automations[automation.id] = automation
    return automation


@app.get("/automations", summary="Lista as automações", tags=["automations"])
def list_automations() -> list[AutomationRead]:
    return list(_automations.values())


@app.get(
    "/automations/{automation_id}",
    summary="Consulta uma automação",
    tags=["automations"],
)
def get_automation(automation_id: int) -> AutomationRead:
    automation = _automations.get(automation_id)
    if automation is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Automation not found",
        )
    return automation


@app.delete(
    "/automations/{automation_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Exclui uma automação",
    tags=["automations"],
)
def delete_automation(automation_id: int) -> None:
    if automation_id not in _automations:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Automation not found",
        )
    del _automations[automation_id]
