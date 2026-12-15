from fastapi import APIRouter, Depends, status

from torre.api.deps import ApiKeyServiceDep, get_current_admin
from torre.schemas import ApiKeyCreate, ApiKeyCreated, ApiKeyRead

# Gerenciar chaves é coisa de administrador: todas as rotas exigem login de administrador.
# Um login somente leitura não vê nem os prefixos das chaves.
router = APIRouter(tags=["api-keys"], dependencies=[Depends(get_current_admin)])


@router.post(
    "/automations/{automation_id}/api-keys",
    status_code=status.HTTP_201_CREATED,
    summary="Gera uma chave para a automação (a chave completa aparece só agora)",
)
def create_api_key(
    automation_id: int, payload: ApiKeyCreate, service: ApiKeyServiceDep
) -> ApiKeyCreated:
    api_key, raw_key = service.create(automation_id, payload.name)
    read = ApiKeyRead.model_validate(api_key)
    return ApiKeyCreated(**read.model_dump(), key=raw_key)


@router.get(
    "/automations/{automation_id}/api-keys",
    summary="Lista as chaves de uma automação (sem a chave completa)",
)
def list_api_keys(automation_id: int, service: ApiKeyServiceDep) -> list[ApiKeyRead]:
    return [ApiKeyRead.model_validate(k) for k in service.list_for_automation(automation_id)]


@router.post("/api-keys/{api_key_id}/revoke", summary="Revoga uma chave")
def revoke_api_key(api_key_id: int, service: ApiKeyServiceDep) -> ApiKeyRead:
    return ApiKeyRead.model_validate(service.revoke(api_key_id))
