from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from torre.api.deps import CurrentApiKeyDep, RunServiceDep, get_current_user
from torre.schemas import RunFail, RunRead
from torre.services.api_keys import ApiKeyService

router = APIRouter(tags=["runs"])


# --- Rotas de robô: exigem a API key da própria automação ---


@router.post(
    "/automations/{automation_id}/runs",
    status_code=status.HTTP_201_CREATED,
    summary="Registra o início de uma execução (robô, com X-API-Key)",
)
def start_run(automation_id: int, api_key: CurrentApiKeyDep, service: RunServiceDep) -> RunRead:
    ApiKeyService.ensure_can_act_on(api_key, automation_id)
    return RunRead.model_validate(service.start(automation_id))


@router.post(
    "/runs/{run_id}/finish",
    summary="Registra que a execução terminou com sucesso (robô, com X-API-Key)",
)
def finish_run(run_id: int, api_key: CurrentApiKeyDep, service: RunServiceDep) -> RunRead:
    run = service.get(run_id)
    ApiKeyService.ensure_can_act_on(api_key, run.automation_id)
    return RunRead.model_validate(service.finish(run_id))


@router.post(
    "/runs/{run_id}/fail",
    summary="Registra que a execução falhou (robô, com X-API-Key)",
)
def fail_run(
    run_id: int, payload: RunFail, api_key: CurrentApiKeyDep, service: RunServiceDep
) -> RunRead:
    run = service.get(run_id)
    ApiKeyService.ensure_can_act_on(api_key, run.automation_id)
    return RunRead.model_validate(service.fail(run_id, payload.error_message))


# --- Rota de pessoa: consulta do painel, exige login ---


@router.get(
    "/automations/{automation_id}/runs",
    summary="Lista as execuções de uma automação (pessoa, com login)",
    dependencies=[Depends(get_current_user)],
)
def list_runs(
    automation_id: int,
    service: RunServiceDep,
    limit: Annotated[
        int | None, Query(ge=1, le=1000, description="Só as N mais recentes. Sem limit: todas")
    ] = None,
) -> list[RunRead]:
    runs = service.list_for_automation(automation_id, limit)
    return [RunRead.model_validate(run) for run in runs]
