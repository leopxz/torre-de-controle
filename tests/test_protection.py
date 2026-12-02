from fastapi.testclient import TestClient

VALID_PAYLOAD = {"name": "monitor-incidentes", "platform": "python", "heartbeat_interval_min": 10}


def test_list_automations_without_token_returns_401(client: TestClient) -> None:
    response = client.get("/automations")

    assert response.status_code == 401


def test_create_automation_without_token_returns_401(client: TestClient) -> None:
    response = client.post("/automations", json=VALID_PAYLOAD)

    assert response.status_code == 401


def test_delete_automation_without_token_returns_401(client: TestClient) -> None:
    response = client.delete("/automations/1")

    assert response.status_code == 401


def test_health_stays_open(client: TestClient) -> None:
    response = client.get("/health")

    assert response.status_code == 200


def test_list_runs_without_login_returns_401(client: TestClient) -> None:
    response = client.get("/automations/1/runs")

    assert response.status_code == 401


def test_create_api_key_without_login_returns_401(client: TestClient) -> None:
    response = client.post("/automations/1/api-keys", json={"name": "robo-teste"})

    assert response.status_code == 401
