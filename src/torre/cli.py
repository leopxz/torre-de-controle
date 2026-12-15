"""Comandos de administração da Torre.

Uso:
    uv run python -m torre.cli create-user
    uv run python -m torre.cli reset-password
    uv run python -m torre.cli set-role

As senhas são digitadas às cegas (getpass): não aparecem na tela nem ficam no
histórico do terminal.
"""

import argparse
import getpass

from pydantic import ValidationError

from torre.db import SessionLocal
from torre.exceptions import UserEmailConflictError, UserNotFoundError
from torre.repositories.users import SqlAlchemyUserRepository
from torre.schemas import ROLE_LABELS, PasswordReset, UserCreate, UserRole
from torre.services.users import UserService

ROLE_CHOICES = {"1": UserRole.ADMIN, "2": UserRole.VIEWER}
ROLE_QUESTION = "Tipo de acesso (1 = administrador, 2 = somente leitura) [1]: "


def ask_role() -> UserRole:
    """Pergunta o tipo de acesso. Enter vazio = administrador, como era antes."""
    answer = input(ROLE_QUESTION).strip() or "1"
    if answer not in ROLE_CHOICES:
        print("Responda 1 (administrador) ou 2 (somente leitura). Nada foi alterado.")
        raise SystemExit(1)
    return ROLE_CHOICES[answer]


def create_user() -> None:
    email = input("E-mail: ")
    full_name = input("Nome completo: ")
    password = getpass.getpass("Senha (mínimo 8 caracteres): ")
    role = ask_role()
    try:
        data = UserCreate(email=email, full_name=full_name, password=password, role=role)
    except ValidationError as exc:
        print(f"Dados inválidos:\n{exc}")
        raise SystemExit(1) from exc

    with SessionLocal() as session:
        service = UserService(SqlAlchemyUserRepository(session))
        try:
            user = service.register(data)
        except UserEmailConflictError as exc:
            print(exc)
            raise SystemExit(1) from exc

    print(f"Usuário criado: {user.email} (id {user.id}, {ROLE_LABELS[UserRole(user.role)]})")


def reset_password() -> None:
    """Define uma senha nova para alguém que já existe (ex.: senha esquecida)."""
    email = input("E-mail: ")
    password = getpass.getpass("Nova senha (mínimo 8 caracteres): ")
    confirmation = getpass.getpass("Repita a nova senha: ")
    if password != confirmation:
        print("As senhas não conferem. Nada foi alterado.")
        raise SystemExit(1)
    try:
        data = PasswordReset(password=password)
    except ValidationError as exc:
        print("A senha precisa ter de 8 a 128 caracteres. Nada foi alterado.")
        raise SystemExit(1) from exc

    with SessionLocal() as session:
        service = UserService(SqlAlchemyUserRepository(session))
        try:
            user = service.change_password(email, data.password)
        except UserNotFoundError as exc:
            print(f"{exc}. Nada foi alterado.")
            raise SystemExit(1) from exc

    print(f"Senha redefinida: {user.email} (id {user.id})")


def set_role() -> None:
    """Troca o tipo de acesso de alguém que já existe (administrador ou somente leitura)."""
    email = input("E-mail: ")
    role = ask_role()
    with SessionLocal() as session:
        service = UserService(SqlAlchemyUserRepository(session))
        try:
            user = service.change_role(email, role)
        except UserNotFoundError as exc:
            print(f"{exc}. Nada foi alterado.")
            raise SystemExit(1) from exc

    print(f"Tipo de acesso alterado: {user.email} agora é {ROLE_LABELS[role]}")


def main() -> None:
    parser = argparse.ArgumentParser(prog="torre")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("create-user", help="Cria uma pessoa com acesso à Torre")
    commands.add_parser("reset-password", help="Define uma senha nova para uma pessoa")
    commands.add_parser("set-role", help="Troca o tipo de acesso: administrador ou somente leitura")
    args = parser.parse_args()

    if args.command == "create-user":
        create_user()
    elif args.command == "reset-password":
        reset_password()
    elif args.command == "set-role":
        set_role()


if __name__ == "__main__":
    main()
