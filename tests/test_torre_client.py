import json
import logging

import pytest
from clients.torre_client import Sender, TorreClient, TorreRun
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from torre.models import Automation, Run
from torre.repositories.api_keys import SqlAlchemyApiKeyRepository
from torre.repositories.automations import SqlAlchemyAutomationRepository
from torre.schemas import RunStatus
from torre.services.api_keys import ApiKeyService

FAKE_KEY = "torre_chave-ficticia-somente-para-testes"


class FakeSender:
    """Remetente falso: anota as chamadas e devolve respostas prontas."""

    def __init__(self, start_response: bytes = b'{"id": 7}', error: Exception | None = None):
        self.start_response = start_response
        self.error = error
        self.calls: list[tuple[str, dict[str, str], bytes | None]] = []

    def __call__(
        self, url: str, headers: dict[str, str], body: bytes | None, timeout: float
    ) -> bytes:
        self.calls.append((url, headers, body))
        if self.error is not None:
            raise self.error
        if url.endswith("/runs") and "/automations/" in url:
            return self.start_response
        return b"{}"

    @property
    def paths(self) -> list[str]:
        return [url.removeprefix("http://torre.test") for url, _, _ in self.calls]


def _client(sender: FakeSender, api_key: str = FAKE_KEY) -> TorreClient:
    return TorreClient(api_key=api_key, base_url="http://torre.test", send=sender)


# --- Caminho feliz ---


def test_success_registers_start_and_finish() -> None:
    sender = FakeSender()

    with TorreRun(automation_id=3, client=_client(sender)):
        pass

    assert sender.paths == ["/automations/3/runs", "/runs/7/finish"]
    assert sender.calls[0][1]["X-API-Key"] == FAKE_KEY


def test_sys_exit_zero_counts_as_success() -> None:
    sender = FakeSender()

    with pytest.raises(SystemExit), TorreRun(automation_id=3, client=_client(sender)):
        raise SystemExit(0)

    assert sender.paths[-1] == "/runs/7/finish"


# --- Quando o robô falha ---


def test_robot_error_is_registered_and_still_raised() -> None:
    sender = FakeSender()

    with pytest.raises(ValueError), TorreRun(automation_id=3, client=_client(sender)):
        raise ValueError("falha fictícia")

    url, _, body = sender.calls[-1]
    assert url.endswith("/runs/7/fail")
    assert body is not None
    mensagem = json.loads(body)["error_message"]
    assert mensagem.startswith("ValueError em test_torre_client.py:")


def test_error_message_never_includes_the_exception_text() -> None:
    sender = FakeSender()

    with pytest.raises(ValueError), TorreRun(automation_id=3, client=_client(sender)):
        raise ValueError("CPF 123.456.789-00 do cliente fictício")

    body = sender.calls[-1][2]
    assert body is not None
    assert "123.456" not in body.decode()  # dado sensível não sai do robô


def test_step_is_included_in_the_error_message() -> None:
    sender = FakeSender()

    with (
        pytest.raises(RuntimeError),
        TorreRun(automation_id=3, client=_client(sender)) as execucao,
    ):
        execucao.etapa = "enviando o e-mail"
        raise RuntimeError("falha fictícia")

    body = sender.calls[-1][2]
    assert body is not None
    assert "etapa: enviando o e-mail" in json.loads(body)["error_message"]


# --- A Torre nunca derruba o robô ---


def test_torre_offline_does_not_break_the_robot(caplog: pytest.LogCaptureFixture) -> None:
    sender = FakeSender(error=ConnectionRefusedError("Torre desligada"))
    resultado = []

    with caplog.at_level(logging.WARNING), TorreRun(automation_id=3, client=_client(sender)):
        resultado.append("o trabalho do robô foi feito")

    assert resultado == ["o trabalho do robô foi feito"]
    assert "Torre indisponível" in caplog.text
    assert FAKE_KEY not in caplog.text  # a chave nunca vai para o log


def test_without_api_key_nothing_is_sent(caplog: pytest.LogCaptureFixture) -> None:
    sender = FakeSender()

    with caplog.at_level(logging.WARNING), TorreRun(3, client=_client(sender, api_key="")):
        pass

    assert sender.calls == []
    assert "TORRE_API_KEY não configurada" in caplog.text


def test_invalid_start_response_skips_finish() -> None:
    sender = FakeSender(start_response=b"isto nao e json")

    with TorreRun(automation_id=3, client=_client(sender)):
        pass

    assert sender.paths == ["/automations/3/runs"]  # sem id, não há o que finalizar


# --- Integração: o cliente de verdade contra a API de verdade ---


def _sender_for(test_client: TestClient) -> Sender:
    """Remetente que entrega as requisições à API dentro do próprio teste."""

    def send(url: str, headers: dict[str, str], body: bytes | None, timeout: float) -> bytes:
        response = test_client.post(
            url.removeprefix("http://torre.test"), headers=headers, content=body
        )
        response.raise_for_status()
        return response.content

    return send


def _automation_with_key(session: Session) -> tuple[Automation, str]:
    automation = Automation(name="robo-cliente-teste", platform="python", heartbeat_interval_min=60)
    session.add(automation)
    session.commit()
    service = ApiKeyService(
        api_keys=SqlAlchemyApiKeyRepository(session),
        automations=SqlAlchemyAutomationRepository(session),
    )
    _, raw_key = service.create(automation.id, "chave-do-teste")
    return automation, raw_key


def test_end_to_end_success_is_stored(client: TestClient, session: Session) -> None:
    automation, raw_key = _automation_with_key(session)
    torre = TorreClient(api_key=raw_key, base_url="http://torre.test", send=_sender_for(client))

    with TorreRun(automation.id, client=torre):
        pass

    run = session.scalars(select(Run).where(Run.automation_id == automation.id)).one()
    assert run.status == RunStatus.SUCCEEDED
    assert run.finished_at is not None


def test_end_to_end_failure_is_stored(client: TestClient, session: Session) -> None:
    automation, raw_key = _automation_with_key(session)
    torre = TorreClient(api_key=raw_key, base_url="http://torre.test", send=_sender_for(client))

    with pytest.raises(RuntimeError), TorreRun(automation.id, client=torre):
        raise RuntimeError("falha fictícia")

    run = session.scalars(select(Run).where(Run.automation_id == automation.id)).one()
    assert run.status == RunStatus.FAILED
    assert run.error_message is not None
    assert run.error_message.startswith("RuntimeError em test_torre_client.py:")
