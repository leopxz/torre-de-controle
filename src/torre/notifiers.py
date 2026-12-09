"""Canais de alerta: por onde a Torre avisa as pessoas."""

import logging
import smtplib
from email.header import Header
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from torre.services.alerts import Notifier
from torre.settings import Settings

logger = logging.getLogger("torre.alertas")


class LogNotifier:
    """Só escreve o alerta no log. É o padrão no desenvolvimento: nada sai da máquina."""

    def send(self, subject: str, body: str) -> None:
        logger.warning("ALERTA (canal: log)\n%s\n\n%s", subject, body)


class SmtpNotifier:
    """Envia o alerta por e-mail, pelo relay SMTP interno (sem autenticação)."""

    def __init__(
        self,
        host: str,
        port: int,
        sender: str,
        recipients: list[str],
        timeout: float = 30,
    ) -> None:
        self._host = host
        self._port = port
        self._sender = sender
        # Endereços individuais: relays costumam descartar, em silêncio, e-mails para grupos.
        self._recipients = recipients
        self._timeout = timeout

    def send(self, subject: str, body: str) -> None:
        # MIMEMultipart, e não EmailMessage: é o formato que o relay interno aceita.
        message = MIMEMultipart()
        # .encode() devolve o assunto já codificado em UTF-8 (RFC 2047), para os acentos.
        message["Subject"] = Header(subject, "utf-8").encode()
        message["From"] = self._sender
        message["To"] = ", ".join(self._recipients)
        message.attach(MIMEText(body, "plain", "utf-8"))
        with smtplib.SMTP(self._host, self._port, timeout=self._timeout) as smtp:
            smtp.sendmail(self._sender, self._recipients, message.as_string())


def build_notifier(settings: Settings) -> Notifier:
    """Escolhe o canal pela configuração."""
    if settings.alert_channel == "email":
        return SmtpNotifier(
            host=settings.smtp_host,
            port=settings.smtp_port,
            sender=settings.alert_email_from,
            recipients=settings.alert_recipients,
        )
    return LogNotifier()
