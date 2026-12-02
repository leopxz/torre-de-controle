import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from pwdlib import PasswordHash

from torre.settings import get_settings

_password_hash = PasswordHash.recommended()

# Hash de uma senha qualquer, usado quando o e-mail não existe,
# para o login levar o mesmo tempo nos dois casos (evita ataque de tempo).
DUMMY_HASH = _password_hash.hash("senha-ficticia-para-tempo-constante")

API_KEY_PREFIX = "torre_"


def hash_password(password: str) -> str:
    """Gera o hash da senha. O salt aleatório já vem embutido no resultado."""
    return _password_hash.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    """Confere se a senha digitada corresponde ao hash guardado."""
    return _password_hash.verify(password, password_hash)


def create_access_token(subject: str) -> str:
    """Gera um JWT assinado para o usuário, com validade limitada."""
    settings = get_settings()
    now = datetime.now(UTC)
    payload: dict[str, Any] = {
        "sub": subject,
        "iat": now,
        "exp": now + timedelta(minutes=settings.access_token_expire_minutes),
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> str | None:
    """Devolve o 'sub' se o token for válido e não expirado; senão, None."""
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
        )
    except jwt.InvalidTokenError:
        return None
    subject = payload.get("sub")
    return subject if isinstance(subject, str) else None


def generate_api_key() -> str:
    """Gera uma chave nova: o prefixo da Torre + 32 bytes aleatórios."""
    return API_KEY_PREFIX + secrets.token_urlsafe(32)


def hash_api_key(key: str) -> str:
    """SHA-256 da chave: sempre o mesmo resultado para a mesma chave."""
    return hashlib.sha256(key.encode()).hexdigest()
