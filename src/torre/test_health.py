from fastapi.testclient import TestClient

from torre.main import app

client = TestClient(app)


def test_health_retorna_ok() -> None:
    # Act
    resposta = client.get("/health")

    # Assert
    assert resposta.status_code == 200
    assert resposta.json() == {"status": "ok"}  