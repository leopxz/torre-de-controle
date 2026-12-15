from torre.exceptions import InvalidCredentialsError, UserEmailConflictError, UserNotFoundError
from torre.models import User
from torre.repositories.users import UserRepository
from torre.schemas import UserCreate, UserRole
from torre.security import DUMMY_HASH, decode_access_token, hash_password, verify_password


class UserService:
    """Regras de negócio de usuários: cadastro e autenticação."""

    def __init__(self, repository: UserRepository) -> None:
        self._repository = repository

    def register(self, data: UserCreate) -> User:
        email = data.email.strip().lower()
        if self._repository.get_by_email(email) is not None:
            raise UserEmailConflictError(email)
        user = User(
            email=email,
            full_name=data.full_name,
            password_hash=hash_password(data.password),
            role=data.role.value,
        )
        return self._repository.add(user)

    def change_role(self, email: str, role: UserRole) -> User:
        """Troca o tipo de acesso de alguém (uso administrativo, pela linha de comando)."""
        user = self._repository.get_by_email(email.strip().lower())
        if user is None:
            raise UserNotFoundError(email)
        user.role = role.value
        return self._repository.save(user)

    def change_password(self, email: str, new_password: str) -> User:
        """Troca a senha de alguém (uso administrativo, pela linha de comando)."""
        user = self._repository.get_by_email(email.strip().lower())
        if user is None:
            raise UserNotFoundError(email)
        user.password_hash = hash_password(new_password)
        return self._repository.save(user)

    def authenticate(self, email: str, password: str) -> User:
        user = self._repository.get_by_email(email.strip().lower())
        if user is None:
            verify_password(password, DUMMY_HASH)  # mesmo tempo de resposta
            raise InvalidCredentialsError()
        if not user.is_active or not verify_password(password, user.password_hash):
            raise InvalidCredentialsError()
        return user

    def get_by_access_token(self, token: str) -> User | None:
        """Devolve o usuário dono do token, se o token for válido e o usuário estiver ativo."""
        subject = decode_access_token(token)
        if subject is None or not subject.isdigit():
            return None
        user = self._repository.get(int(subject))
        if user is None or not user.is_active:
            return None
        return user
