"""Comandos de administração da Torre.

Uso: uv run python -m torre.cli create-user
"""

import argparse
import getpass

from pydantic import ValidationError

from torre.db import SessionLocal
from torre.exceptions import UserEmailConflictError
from torre.repositories.users import SqlAlchemyUserRepository
from torre.schemas import UserCreate
from torre.services.users import UserService


def create_user() -> None:
    email = input("E-mail: ")
    full_name = input("Nome completo: ")
    password = getpass.getpass("Senha (mínimo 8 caracteres): ")
    try:
        data = UserCreate(email=email, full_name=full_name, password=password)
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

    print(f"Usuário criado: {user.email} (id {user.id})")


def main() -> None:
    parser = argparse.ArgumentParser(prog="torre")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("create-user", help="Cria uma pessoa com acesso à Torre")
    args = parser.parse_args()

    if args.command == "create-user":
        create_user()


if __name__ == "__main__":
    main()
