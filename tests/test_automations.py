from typing import Any

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client(client: TestClient, auth_headers: dict[str, str]) -> TestClient:
    """Neste arquivo, todas as chamadas já vão autenticadas."""
    client.headers.update(auth_headers)
    return client


VALID_PAYLOAD: dict[str, object] = {
    "name": "monitor-incidentes",
    "platform": "python",
    "heartbeat_interval_min": 10,
}


def _create(client: TestClient, **overrides: object) -> dict[str, Any]:
    response = client.post("/automations", json={**VALID_PAYLOAD, **overrides})
    assert response.status_code == 201
    body: dict[str, Any] = response.json()
    return body


# --- Cadastro ---


def test_create_automation_returns_201(client: TestClient) -> None:
    response = client.post("/automations", json=VALID_PAYLOAD)

    assert response.status_code == 201
    body = response.json()
    assert body["name"] == VALID_PAYLOAD["name"]
    assert body["active"] is True
    assert isinstance(body["id"], int)
    assert "created_at" in body


@pytest.mark.parametrize(
    ("field", "invalid_value"),
    [
        ("name", "ab"),
        ("platform", "excel"),
        ("heartbeat_interval_min", 0),
        ("heartbeat_interval_min", 11521),
        ("minutes_saved_per_run", -1),
        ("minutes_saved_per_run", 1441),
    ],
)
def test_create_automation_rejects_invalid_data(
    client: TestClient, field: str, invalid_value: object
) -> None:
    payload = {**VALID_PAYLOAD, field: invalid_value}

    response = client.post("/automations", json=payload)

    assert response.status_code == 422


def test_create_automation_requires_platform(client: TestClient) -> None:
    payload = {k: v for k, v in VALID_PAYLOAD.items() if k != "platform"}

    response = client.post("/automations", json=payload)

    assert response.status_code == 422


def test_create_automation_ignores_client_id(client: TestClient) -> None:
    payload = {**VALID_PAYLOAD, "id": 999}

    response = client.post("/automations", json=payload)

    assert response.status_code == 201
    assert response.json()["id"] != 999


def test_minutes_saved_defaults_to_zero(client: TestClient) -> None:
    """Compatibilidade: quem não manda o campo continua funcionando."""
    body = _create(client)

    assert body["minutes_saved_per_run"] == 0


def test_create_automation_accepts_minutes_saved(client: TestClient) -> None:
    body = _create(client, minutes_saved_per_run=15)

    assert body["minutes_saved_per_run"] == 15


# --- Listar e consultar ---


def test_list_automations_returns_all(client: TestClient) -> None:
    _create(client, name="automacao-a")
    _create(client, name="automacao-b")

    response = client.get("/automations")

    assert response.status_code == 200
    assert len(response.json()) == 2


def test_get_automation_returns_it(client: TestClient) -> None:
    created = _create(client)

    response = client.get(f"/automations/{created['id']}")

    assert response.status_code == 200
    assert response.json()["name"] == created["name"]


def test_get_unknown_automation_returns_404(client: TestClient) -> None:
    response = client.get("/automations/99999")

    assert response.status_code == 404
    assert response.json()["detail"] == "Automation 99999 not found"


def test_get_automation_with_invalid_id_returns_422(client: TestClient) -> None:
    response = client.get("/automations/abc")

    assert response.status_code == 422


# --- Alterar (PATCH) ---


def test_patch_changes_only_sent_fields(client: TestClient) -> None:
    created = _create(client)

    response = client.patch(
        f"/automations/{created['id']}", json={"minutes_saved_per_run": 20, "active": False}
    )

    assert response.status_code == 200
    body = response.json()
    assert body["minutes_saved_per_run"] == 20
    assert body["active"] is False
    assert body["heartbeat_interval_min"] == 10  # não foi enviado: continua igual
    assert body["name"] == created["name"]


def test_patch_can_clear_description(client: TestClient) -> None:
    created = _create(client, description="Descrição fictícia")

    response = client.patch(f"/automations/{created['id']}", json={"description": None})

    assert response.status_code == 200
    assert response.json()["description"] is None


@pytest.mark.parametrize(
    "field",
    ["heartbeat_interval_min", "active_days", "window_start", "minutes_saved_per_run", "active"],
)
def test_patch_rejects_null_for_required_fields(client: TestClient, field: str) -> None:
    created = _create(client)

    response = client.patch(f"/automations/{created['id']}", json={field: None})

    assert response.status_code == 422


def test_patch_rejects_out_of_range_values(client: TestClient) -> None:
    created = _create(client)

    response = client.patch(f"/automations/{created['id']}", json={"heartbeat_interval_min": 0})

    assert response.status_code == 422


def test_patch_unknown_automation_returns_404(client: TestClient) -> None:
    response = client.patch("/automations/99999", json={"active": False})

    assert response.status_code == 404


# --- Excluir ---


def test_delete_automation_removes_it(client: TestClient) -> None:
    created = _create(client)

    delete_response = client.delete(f"/automations/{created['id']}")
    get_response = client.get(f"/automations/{created['id']}")

    assert delete_response.status_code == 204
    assert get_response.status_code == 404


def test_delete_unknown_automation_returns_404(client: TestClient) -> None:
    response = client.delete("/automations/99999")

    assert response.status_code == 404


def test_create_automation_with_duplicate_name_returns_409(client: TestClient) -> None:
    _create(client, name="elogio-diario")

    response = client.post("/automations", json={**VALID_PAYLOAD, "name": "elogio-diario"})

    assert response.status_code == 409
    assert "elogio-diario" in response.json()["detail"]
