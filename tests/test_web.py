from fastapi.testclient import TestClient


def test_painel_returns_full_html_page(client: TestClient) -> None:
    response = client.get("/painel")

    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    assert "<html" in response.text
    assert "Torre de Controle" in response.text


def test_status_partial_returns_only_a_fragment(client: TestClient) -> None:
    response = client.get("/painel/status")

    assert response.status_code == 200
    assert "<html" not in response.text
    assert "API no ar" in response.text


def test_static_css_is_served(client: TestClient) -> None:
    response = client.get("/static/painel.css")

    assert response.status_code == 200
    assert "--fundo" in response.text
