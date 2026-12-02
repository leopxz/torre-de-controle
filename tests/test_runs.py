import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client(client: TestClient, auth_headers: dict[str, str]) -> TestClient:
    """Neste arquivo, todas as chamadas já vão autenticadas."""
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


def _start_run(client: TestClient, automation_id: int) -> int:
    response = client.post(f"/automations/{automation_id}/runs")
    assert response.status_code == 201
    run_id: int = response.json()["id"]
    return run_id


def test_start_run_returns_201_running(client: TestClient) -> None:
    automation_id = _create_automation(client)

    response = client.post(f"/automations/{automation_id}/runs")

    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "running"
    assert body["automation_id"] == automation_id
    assert body["finished_at"] is None


def test_start_run_for_unknown_automation_returns_404(client: TestClient) -> None:
    response = client.post("/automations/99999/runs")

    assert response.status_code == 404


def test_finish_run_returns_succeeded(client: TestClient) -> None:
    run_id = _start_run(client, _create_automation(client))

    response = client.post(f"/runs/{run_id}/finish")

    assert response.status_code == 200
    assert response.json()["status"] == "succeeded"
    assert response.json()["finished_at"] is not None


def test_fail_run_records_message(client: TestClient) -> None:
    run_id = _start_run(client, _create_automation(client))

    response = client.post(f"/runs/{run_id}/fail", json={"error_message": "Timeout no SMTP"})

    assert response.status_code == 200
    assert response.json()["status"] == "failed"
    assert response.json()["error_message"] == "Timeout no SMTP"


def test_fail_run_with_empty_message_returns_422(client: TestClient) -> None:
    run_id = _start_run(client, _create_automation(client))

    response = client.post(f"/runs/{run_id}/fail", json={"error_message": ""})

    assert response.status_code == 422


def test_finish_twice_returns_409(client: TestClient) -> None:
    run_id = _start_run(client, _create_automation(client))
    client.post(f"/runs/{run_id}/finish")

    response = client.post(f"/runs/{run_id}/finish")

    assert response.status_code == 409


def test_list_runs_returns_newest_first(client: TestClient) -> None:
    automation_id = _create_automation(client)
    first = _start_run(client, automation_id)
    second = _start_run(client, automation_id)

    response = client.get(f"/automations/{automation_id}/runs")

    assert response.status_code == 200
    assert [run["id"] for run in response.json()] == [second, first]


def test_deleting_automation_deletes_its_runs(client: TestClient) -> None:
    automation_id = _create_automation(client)
    run_id = _start_run(client, automation_id)

    client.delete(f"/automations/{automation_id}")
    response = client.post(f"/runs/{run_id}/finish")

    assert response.status_code == 404
