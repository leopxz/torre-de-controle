from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from torre.db import get_session
from torre.models import Automation
from torre.schemas import AutomationCreate, AutomationRead

app = FastAPI(title="Torre de Controle")

# "Uma sessão com o banco, entregue pelo FastAPI a cada requisição."
SessionDep = Annotated[Session, Depends(get_session)]


@app.get("/health", summary="Verifica se a API está no ar", tags=["sistema"])
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post(
    "/automations",
    status_code=status.HTTP_201_CREATED,
    summary="Cadastra uma automação",
    tags=["automations"],
)
def create_automation(payload: AutomationCreate, session: SessionDep) -> AutomationRead:
    automation = Automation(**payload.model_dump(mode="json"))
    session.add(automation)
    session.commit()
    session.refresh(automation)
    return AutomationRead.model_validate(automation)


@app.get("/automations", summary="Lista as automações", tags=["automations"])
def list_automations(session: SessionDep) -> list[AutomationRead]:
    automations = session.scalars(select(Automation).order_by(Automation.id)).all()
    return [AutomationRead.model_validate(a) for a in automations]


@app.get(
    "/automations/{automation_id}",
    summary="Consulta uma automação",
    tags=["automations"],
)
def get_automation(automation_id: int, session: SessionDep) -> AutomationRead:
    automation = session.get(Automation, automation_id)
    if automation is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Automation not found",
        )
    return AutomationRead.model_validate(automation)


@app.delete(
    "/automations/{automation_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Exclui uma automação",
    tags=["automations"],
)
def delete_automation(automation_id: int, session: SessionDep) -> None:
    automation = session.get(Automation, automation_id)
    if automation is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Automation not found",
        )
    session.delete(automation)
    session.commit()
