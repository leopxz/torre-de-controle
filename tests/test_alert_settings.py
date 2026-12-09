import pytest
from pydantic import ValidationError

from torre.settings import Settings

# model_validate não lê o .env nem o ambiente: o teste controla todos os valores.
BASE = {
    "database_url": "postgresql+psycopg://ficticio",
    "jwt_secret_key": "x" * 32,
}


def test_email_channel_without_smtp_config_fails_early() -> None:
    with pytest.raises(ValidationError, match="SMTP_HOST"):
        Settings.model_validate({**BASE, "alert_channel": "email"})


def test_recipients_are_split_by_comma() -> None:
    settings = Settings.model_validate(
        {
            **BASE,
            "alert_channel": "email",
            "smtp_host": "smtp.exemplo.local",
            "alert_email_from": "torre@exemplo.local",
            "alert_email_to": "pessoa1@exemplo.local, pessoa2@exemplo.local",
        }
    )

    assert settings.alert_recipients == ["pessoa1@exemplo.local", "pessoa2@exemplo.local"]
