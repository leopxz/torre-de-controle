from fastapi import APIRouter, status

from torre.api.deps import RunServiceDep
from torre.schemas import RunFail, RunRead

router = APIRouter(tags=["runs"])


@router.post(
    "/automations/{automation_id}/runs",
    status_code=status.HTTP_201_CREATED,
    summary="Registra o início de uma execução",
)
def start_run(automation_id: int, service: RunServiceDep) -> RunRead:
    return RunRead.model_validate(service.start(automation_id))


@router.get(
    "/automations/{automation_id}/runs",
    summary="Lista as execuções de uma automação (mais recentes primeiro)",
)
def list_runs(automation_id: int, service: RunServiceDep) -> list[RunRead]:
    return [RunRead.model_validate(run) for run in service.list_for_automation(automation_id)]


@router.post("/runs/{run_id}/finish", summary="Registra que a execução terminou com sucesso")
def finish_run(run_id: int, service: RunServiceDep) -> RunRead:
    return RunRead.model_validate(service.finish(run_id))


@router.post("/runs/{run_id}/fail", summary="Registra que a execução falhou")
def fail_run(run_id: int, payload: RunFail, service: RunServiceDep) -> RunRead:
    return RunRead.model_validate(service.fail(run_id, payload.error_message))
