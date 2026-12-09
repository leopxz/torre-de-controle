from functools import lru_cache
from typing import Literal, Self

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Configurações lidas das variáveis de ambiente (ou do arquivo .env)."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str
    jwt_secret_key: str = Field(min_length=32)
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    # Em produção (com HTTPS), deve ser True: o cookie só viaja por conexão segura.
    cookie_secure: bool = False

    # --- Alertas do vigia ---
    # "log": só escreve no log (padrão, nada sai da máquina). "email": envia pelo SMTP.
    alert_channel: Literal["log", "email"] = "log"
    smtp_host: str = ""
    smtp_port: int = 25
    alert_email_from: str = ""
    # Vários e-mails separados por vírgula. Use endereços individuais, e não grupos.
    alert_email_to: str = ""
    # Endereço do painel, que aparece no texto dos alertas.
    panel_url: str = "http://127.0.0.1:8000"

    @model_validator(mode="after")
    def _check_alert_config(self) -> Self:
        """Falha cedo: canal de e-mail sem servidor, remetente ou destinatário não sobe."""
        if self.alert_channel == "email":
            obrigatorios = {
                "SMTP_HOST": self.smtp_host,
                "ALERT_EMAIL_FROM": self.alert_email_from,
                "ALERT_EMAIL_TO": self.alert_email_to,
            }
            faltando = [nome for nome, valor in obrigatorios.items() if not valor.strip()]
            if faltando:
                raise ValueError(f"Para ALERT_CHANNEL=email, configure: {', '.join(faltando)}")
        return self

    @property
    def alert_recipients(self) -> list[str]:
        return [email.strip() for email in self.alert_email_to.split(",") if email.strip()]


@lru_cache
def get_settings() -> Settings:
    # Os valores vêm do ambiente, e o mypy não sabe disso. Por isso o ignore.
    return Settings()  # type: ignore[call-arg]
