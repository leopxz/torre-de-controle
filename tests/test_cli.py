"""Comando reset-password, com o banco de testes e a digitação simulada."""

from collections.abc import Iterator

import pytest
from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

from torre import cli
from torre.models import User
from torre.security import verify_password


@pytest.fixture
def typed(monkeypatch: pytest.MonkeyPatch, engine: Engine) -> Iterator[list[str]]:
    """Respostas que a pessoa "digita", na ordem: e-mail, senha, confirmação."""
    answers: list[str] = []
    monkeypatch.setattr(cli, "SessionLocal", sessionmaker(bind=engine, expire_on_commit=False))
    monkeypatch.setattr("builtins.input", lambda _prompt="": answers.pop(0))
    monkeypatch.setattr("getpass.getpass", lambda _prompt="": answers.pop(0))
    yield answers


def test_reset_password_changes_the_hash(
    typed: list[str], user: User, session: Session, capsys: pytest.CaptureFixture[str]
) -> None:
    typed += [user.email, "senha-nova-456", "senha-nova-456"]

    cli.reset_password()

    session.refresh(user)
    assert verify_password("senha-nova-456", user.password_hash)
    assert "Senha redefinida" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("password", "confirmation"),
    [("senha-nova-456", "outra-senha-789"), ("curta", "curta")],
    ids=["nao-conferem", "curta-demais"],
)
def test_reset_password_rejects_bad_input_without_changing(
    typed: list[str], user: User, session: Session, password: str, confirmation: str
) -> None:
    old_hash = user.password_hash
    typed += [user.email, password, confirmation]

    with pytest.raises(SystemExit):
        cli.reset_password()

    session.refresh(user)
    assert user.password_hash == old_hash


def test_reset_password_unknown_email(typed: list[str], capsys: pytest.CaptureFixture[str]) -> None:
    typed += ["ninguem@torre.dev", "senha-nova-456", "senha-nova-456"]

    with pytest.raises(SystemExit):
        cli.reset_password()

    assert "Nada foi alterado" in capsys.readouterr().out
