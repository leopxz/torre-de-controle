import pytest

from torre.exceptions import InvalidCredentialsError, UserEmailConflictError, UserNotFoundError
from torre.models import User
from torre.schemas import UserCreate
from torre.security import hash_password, verify_password
from torre.services.users import UserService


class FakeUserRepository:
    """Repositório falso de usuários, em memória."""

    def __init__(self) -> None:
        self.items: dict[int, User] = {}
        self._next_id = 1

    def add(self, user: User) -> User:
        user.id = self._next_id
        user.is_active = True
        self.items[user.id] = user
        self._next_id += 1
        return user

    def get(self, user_id: int) -> User | None:
        return self.items.get(user_id)

    def get_by_email(self, email: str) -> User | None:
        return next((u for u in self.items.values() if u.email == email), None)

    def save(self, user: User) -> User:
        self.items[user.id] = user
        return user


def _data(email: str = "leo@torre.dev", password: str = "senha-forte-123") -> UserCreate:
    return UserCreate(email=email, full_name="Leonardo Paixão", password=password)


@pytest.fixture
def service() -> UserService:
    return UserService(FakeUserRepository())


# --- Hash de senha ---


def test_same_password_produces_different_hashes() -> None:
    first = hash_password("senha-forte-123")
    second = hash_password("senha-forte-123")

    assert first != second
    assert verify_password("senha-forte-123", first)
    assert verify_password("senha-forte-123", second)


def test_wrong_password_does_not_verify() -> None:
    assert not verify_password("outra-senha", hash_password("senha-forte-123"))


# --- Cadastro ---


def test_register_stores_hash_not_password(service: UserService) -> None:
    user = service.register(_data())

    assert user.password_hash != "senha-forte-123"
    assert user.password_hash.startswith("$argon2")


def test_register_normalizes_email(service: UserService) -> None:
    user = service.register(_data(email="Leo@Torre.DEV"))

    assert user.email == "leo@torre.dev"


def test_register_rejects_duplicate_email(service: UserService) -> None:
    service.register(_data(email="leo@torre.dev"))

    with pytest.raises(UserEmailConflictError):
        service.register(_data(email="LEO@torre.dev"))


# --- Autenticação ---


def test_authenticate_with_correct_password(service: UserService) -> None:
    service.register(_data())

    user = service.authenticate("leo@torre.dev", "senha-forte-123")

    assert user.email == "leo@torre.dev"


def test_authenticate_with_wrong_password_raises(service: UserService) -> None:
    service.register(_data())

    with pytest.raises(InvalidCredentialsError):
        service.authenticate("leo@torre.dev", "senha-errada")


def test_authenticate_unknown_email_raises(service: UserService) -> None:
    with pytest.raises(InvalidCredentialsError):
        service.authenticate("ninguem@torre.dev", "qualquer-senha")


def test_authenticate_inactive_user_raises(service: UserService) -> None:
    user = service.register(_data())
    user.is_active = False

    with pytest.raises(InvalidCredentialsError):
        service.authenticate("leo@torre.dev", "senha-forte-123")


# --- Troca de senha (reset-password) ---


def test_change_password_replaces_the_old_one(service: UserService) -> None:
    service.register(_data(password="senha-antiga-123"))

    service.change_password("leo@torre.dev", "senha-nova-456")

    assert service.authenticate("leo@torre.dev", "senha-nova-456").email == "leo@torre.dev"
    with pytest.raises(InvalidCredentialsError):
        service.authenticate("leo@torre.dev", "senha-antiga-123")


def test_change_password_normalizes_email(service: UserService) -> None:
    service.register(_data())

    user = service.change_password("  LEO@Torre.dev ", "senha-nova-456")

    assert user.email == "leo@torre.dev"


def test_change_password_of_unknown_email_fails(service: UserService) -> None:
    with pytest.raises(UserNotFoundError):
        service.change_password("ninguem@torre.dev", "senha-nova-456")
