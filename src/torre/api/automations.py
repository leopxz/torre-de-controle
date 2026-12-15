from fastapi import APIRouter, Depends, status

from torre.api.deps import AutomationServiceDep, get_current_admin, get_current_user
from torre.schemas import AutomationCreate, AutomationRead, AutomationUpdate

# Toda rota deste router exige login: a dependência roda antes de cada uma.
# As que alteram algo exigem, além disso, um administrador (somente leitura recebe 403).
router = APIRouter(
    prefix="/automations",
    tags=["automations"],
    dependencies=[Depends(get_current_user)],
)


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    summary="Cadastra uma automação",
    dependencies=[Depends(get_current_admin)],
)
def create_automation(payload: AutomationCreate, service: AutomationServiceDep) -> AutomationRead:
    return AutomationRead.model_validate(service.create(payload))


@router.get("", summary="Lista as automações")
def list_automations(service: AutomationServiceDep) -> list[AutomationRead]:
    return [AutomationRead.model_validate(a) for a in service.list_all()]


@router.get("/{automation_id}", summary="Consulta uma automação")
def get_automation(automation_id: int, service: AutomationServiceDep) -> AutomationRead:
    return AutomationRead.model_validate(service.get(automation_id))


@router.patch(
    "/{automation_id}",
    summary="Altera uma automação (só os campos enviados)",
    dependencies=[Depends(get_current_admin)],
)
def update_automation(
    automation_id: int, payload: AutomationUpdate, service: AutomationServiceDep
) -> AutomationRead:
    return AutomationRead.model_validate(service.update(automation_id, payload))


@router.delete(
    "/{automation_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Exclui uma automação",
    dependencies=[Depends(get_current_admin)],
)
def delete_automation(automation_id: int, service: AutomationServiceDep) -> None:
    service.delete(automation_id)
