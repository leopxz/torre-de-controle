import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client(client: TestClient, auth_headers: dict[str, str]) -> TestClient:
    """Uma pessoa logada: cadastra automações, gera chaves e consulta o painel."""
    client.headers.update(auth_headers)
    return client


def _create_automation(client: TestClient, name: str = "monitor-incidentes") -> int:
    response = client.post(
        "/automations",
        json={"name": name, "platform": "python", "heartbeat_interval_min": 10},
    )
    assert response.status_code == 201
    automation_id: int = response.json()["id"]
    return automation_id


def _robot_headers(client: TestClient, automation_id: int) -> dict[str, str]:
    """Gera uma chave para a automação e devolve o cabeçalho que o robô usaria."""
    response = client.post(f"/automations/{automation_id}/api-keys", json={"name": "robo-teste"})
    assert response.status_code == 201
    key: str = response.json()["key"]
    return {"X-API-Key": key}


def _start_run(client: TestClient, automation_id: int, robot: dict[str, str]) -> int:
    response = client.post(f"/automations/{automation_id}/runs", headers=robot)
    assert response.status_code == 201
    run_id: int = response.json()["id"]
    return run_id


# --- O caminho feliz ---


def test_start_run_returns_201_running(client: TestClient) -> None:
    automation_id = _create_automation(client)
    robot = _robot_headers(client, automation_id)

    response = client.post(f"/automations/{automation_id}/runs", headers=robot)

    assert response.status_code == 201
    assert response.json()["status"] == "running"
    assert response.json()["finished_at"] is None


def test_finish_run_returns_succeeded(client: TestClient) -> None:
    automation_id = _create_automation(client)
    robot = _robot_headers(client, automation_id)
    run_id = _start_run(client, automation_id, robot)

    response = client.post(f"/runs/{run_id}/finish", headers=robot)

    assert response.status_code == 200
    assert response.json()["status"] == "succeeded"


def test_fail_run_records_message(client: TestClient) -> None:
    automation_id = _create_automation(client)
    robot = _robot_headers(client, automation_id)
    run_id = _start_run(client, automation_id, robot)

    response = client.post(
        f"/runs/{run_id}/fail", headers=robot, json={"error_message": "Timeout no SMTP"}
    )

    assert response.status_code == 200
    assert response.json()["status"] == "failed"
    assert response.json()["error_message"] == "Timeout no SMTP"


def test_fail_run_with_empty_message_returns_422(client: TestClient) -> None:
    automation_id = _create_automation(client)
    robot = _robot_headers(client, automation_id)
    run_id = _start_run(client, automation_id, robot)

    response = client.post(f"/runs/{run_id}/fail", headers=robot, json={"error_message": ""})

    assert response.status_code == 422


def test_finish_twice_returns_409(client: TestClient) -> None:
    automation_id = _create_automation(client)
    robot = _robot_headers(client, automation_id)
    run_id = _start_run(client, automation_id, robot)
    client.post(f"/runs/{run_id}/finish", headers=robot)

    response = client.post(f"/runs/{run_id}/finish", headers=robot)

    assert response.status_code == 409


def test_list_runs_returns_newest_first(client: TestClient) -> None:
    automation_id = _create_automation(client)
    robot = _robot_headers(client, automation_id)
    first = _start_run(client, automation_id, robot)
    second = _start_run(client, automation_id, robot)

    response = client.get(f"/automations/{automation_id}/runs")

    assert response.status_code == 200
    assert [run["id"] for run in response.json()] == [second, first]


def test_list_runs_with_limit_returns_only_the_newest(client: TestClient) -> None:
    automation_id = _create_automation(client)
    robot = _robot_headers(client, automation_id)
    ids = [_start_run(client, automation_id, robot) for _ in range(3)]

    response = client.get(f"/automations/{automation_id}/runs", params={"limit": 2})

    assert response.status_code == 200
    assert [run["id"] for run in response.json()] == [ids[2], ids[1]]


@pytest.mark.parametrize("limit", [0, 1001])
def test_list_runs_rejects_limit_out_of_range(client: TestClient, limit: int) -> None:
    automation_id = _create_automation(client)

    response = client.get(f"/automations/{automation_id}/runs", params={"limit": limit})

    assert response.status_code == 422


# --- Autenticação e autorização do robô ---


def test_start_run_without_key_returns_401(client: TestClient) -> None:
    automation_id = _create_automation(client)

    response = client.post(f"/automations/{automation_id}/runs")

    assert response.status_code == 401


def test_key_of_another_automation_returns_403(client: TestClient) -> None:
    automation_a = _create_automation(client, "monitor-incidentes")
    automation_b = _create_automation(client, "elogio-diario")
    robot_a = _robot_headers(client, automation_a)

    response = client.post(f"/automations/{automation_b}/runs", headers=robot_a)

    assert response.status_code == 403


def test_key_cannot_act_on_unknown_automation(client: TestClient) -> None:
    automation_id = _create_automation(client)
    robot = _robot_headers(client, automation_id)

    response = client.post("/automations/99999/runs", headers=robot)

    assert response.status_code == 403


def test_finish_with_key_of_another_automation_returns_403(client: TestClient) -> None:
    automation_a = _create_automation(client, "monitor-incidentes")
    automation_b = _create_automation(client, "elogio-diario")
    robot_a = _robot_headers(client, automation_a)
    robot_b = _robot_headers(client, automation_b)
    run_of_b = _start_run(client, automation_b, robot_b)

    response = client.post(f"/runs/{run_of_b}/finish", headers=robot_a)

    assert response.status_code == 403


def test_revoked_key_returns_401(client: TestClient) -> None:
    automation_id = _create_automation(client)
    created = client.post(
        f"/automations/{automation_id}/api-keys", json={"name": "robo-teste"}
    ).json()
    client.post(f"/api-keys/{created['id']}/revoke")

    response = client.post(
        f"/automations/{automation_id}/runs", headers={"X-API-Key": created["key"]}
    )

    assert response.status_code == 401


def test_deleting_automation_invalidates_its_keys(client: TestClient) -> None:
    automation_id = _create_automation(client)
    robot = _robot_headers(client, automation_id)
    run_id = _start_run(client, automation_id, robot)

    client.delete(f"/automations/{automation_id}")
    response = client.post(f"/runs/{run_id}/finish", headers=robot)

    assert response.status_code == 401
