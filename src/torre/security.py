from pwdlib import PasswordHash

_password_hash = PasswordHash.recommended()

# Hash de uma senha qualquer, usado quando o e-mail não existe,
# para o login levar o mesmo tempo nos dois casos (evita ataque de tempo).
DUMMY_HASH = _password_hash.hash("senha-ficticia-para-tempo-constante")


def hash_password(password: str) -> str:
    """Gera o hash da senha. O salt aleatório já vem embutido no resultado."""
    return _password_hash.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    """Confere se a senha digitada corresponde ao hash guardado."""
    return _password_hash.verify(password, password_hash)
