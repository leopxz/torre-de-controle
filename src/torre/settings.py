from functools import lru_cache

from pydantic import Field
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


@lru_cache
def get_settings() -> Settings:
    # Os valores vêm do ambiente, e o mypy não sabe disso. Por isso o ignore.
    return Settings()  # type: ignore[call-arg]
