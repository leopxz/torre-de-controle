import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client(client: TestClient, auth_headers: dict[str, str]) -> TestClient:
    """Neste arquivo, todas as chamadas são de uma pessoa logada."""
    client.headers.update(auth_headers)
    return client


def _create_automation(client: TestClient) -> int:
    response = client.post(
        "/automations",
        json={"name": "monitor-incidentes", "platform": "python", "heartbeat_interval_min": 10},
    )
    assert response.status_code == 201
    automation_id: int = response.json()["id"]
    return automation_id


def test_create_api_key_returns_full_key_once(client: TestClient) -> None:
    automation_id = _create_automation(client)

    response = client.post(f"/automations/{automation_id}/api-keys", json={"name": "vm2"})

    assert response.status_code == 201
    body = response.json()
    assert body["key"].startswith("torre_")
    assert body["prefix"] == body["key"][:12]
    assert body["revoked_at"] is None


def test_list_api_keys_never_shows_key_or_hash(client: TestClient) -> None:
    automation_id = _create_automation(client)
    client.post(f"/automations/{automation_id}/api-keys", json={"name": "vm2"})

    response = client.get(f"/automations/{automation_id}/api-keys")

    assert response.status_code == 200
    item = response.json()[0]
    assert "key" not in item
    assert "key_hash" not in item
    assert item["prefix"].startswith("torre_")


def test_revoke_api_key_sets_revoked_at(client: TestClient) -> None:
    automation_id = _create_automation(client)
    created = client.post(f"/automations/{automation_id}/api-keys", json={"name": "vm2"}).json()

    response = client.post(f"/api-keys/{created['id']}/revoke")

    assert response.status_code == 200
    assert response.json()["revoked_at"] is not None


def test_revoke_twice_keeps_original_date(client: TestClient) -> None:
    automation_id = _create_automation(client)
    created = client.post(f"/automations/{automation_id}/api-keys", json={"name": "vm2"}).json()

    first = client.post(f"/api-keys/{created['id']}/revoke").json()["revoked_at"]
    second = client.post(f"/api-keys/{created['id']}/revoke").json()["revoked_at"]

    assert second == first


def test_create_api_key_for_unknown_automation_returns_404(client: TestClient) -> None:
    response = client.post("/automations/99999/api-keys", json={"name": "vm2"})

    assert response.status_code == 404
