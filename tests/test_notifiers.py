import email
import logging
import smtplib
from email.header import decode_header, make_header
from email.message import Message
from types import TracebackType
from typing import Self

import pytest

from torre.notifiers import LogNotifier, SmtpNotifier


class FakeSMTP:
    """Servidor SMTP falso: guarda o que seria enviado."""

    instances: list["FakeSMTP"] = []

    def __init__(self, host: str, port: int, timeout: float) -> None:
        self.host = host
        self.port = port
        self.sent: list[tuple[str, list[str], str]] = []
        FakeSMTP.instances.append(self)

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        return None

    def sendmail(self, from_addr: str, to_addrs: list[str], msg: str) -> dict[str, object]:
        self.sent.append((from_addr, to_addrs, msg))
        return {}


def test_smtp_notifier_builds_and_sends_the_message(monkeypatch: pytest.MonkeyPatch) -> None:
    FakeSMTP.instances.clear()
    # O notifiers busca o smtplib.SMTP na hora do envio: trocar aqui vale lá.
    monkeypatch.setattr(smtplib, "SMTP", FakeSMTP)
    notifier = SmtpNotifier(
        host="smtp.exemplo.local",
        port=25,
        sender="torre@exemplo.local",
        recipients=["pessoa1@exemplo.local", "pessoa2@exemplo.local"],
    )

    notifier.send("[Torre] 1 problema novo", "Automação fictícia está atrasada.")

    smtp = FakeSMTP.instances[0]
    assert (smtp.host, smtp.port) == ("smtp.exemplo.local", 25)
    from_addr, to_addrs, raw = smtp.sent[0]
    assert from_addr == "torre@exemplo.local"
    assert to_addrs == ["pessoa1@exemplo.local", "pessoa2@exemplo.local"]

    parsed = email.message_from_string(raw)
    assert str(make_header(decode_header(parsed["Subject"]))) == "[Torre] 1 problema novo"

    # Um passo de cada vez: a primeira parte do e-mail, e depois o conteúdo dela em bytes.
    part = parsed.get_payload(0)
    assert isinstance(part, Message)
    payload = part.get_payload(decode=True)
    assert isinstance(payload, bytes)
    assert "Automação fictícia está atrasada." in payload.decode("utf-8")


def test_log_notifier_writes_to_the_log(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.WARNING):
        LogNotifier().send("[Torre] 1 resolvido", "corpo do alerta")

    assert "[Torre] 1 resolvido" in caplog.text
    assert "corpo do alerta" in caplog.text
