import os
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import Session

from torre.db import Base, get_session
from torre.main import app
from torre.models import User
from torre.repositories.users import SqlAlchemyUserRepository
from torre.schemas import UserCreate
from torre.services.users import UserService

TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+psycopg://torre:torre_dev@localhost:5433/torre_test",
)

TEST_USER_PASSWORD = "senha-forte-123"


@pytest.fixture(scope="session")
def engine() -> Iterator[Engine]:
    """Banco de testes: recria as tabelas uma vez por execução do pytest."""
    engine = create_engine(TEST_DATABASE_URL)
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield engine
    engine.dispose()


@pytest.fixture
def session(engine: Engine) -> Iterator[Session]:
    """Uma sessão por teste; no final, esvazia todas as tabelas."""
    with Session(engine, expire_on_commit=False) as session:
        yield session
    tables = ", ".join(table.name for table in Base.metadata.sorted_tables)
    with engine.begin() as connection:
        connection.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))


@pytest.fixture
def client(session: Session) -> Iterator[TestClient]:
    """Cliente HTTP da API, usando o banco de testes no lugar do real."""
    app.dependency_overrides[get_session] = lambda: session
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def user_password() -> str:
    """A senha do usuário de testes."""
    return TEST_USER_PASSWORD


@pytest.fixture
def user(session: Session, user_password: str) -> User:
    """Uma pessoa cadastrada no banco de testes."""
    service = UserService(SqlAlchemyUserRepository(session))
    data = UserCreate(
        email="leo@torre.dev",
        full_name="Leonardo Paixão",
        password=user_password,
    )
    return service.register(data)


@pytest.fixture
def auth_headers(client: TestClient, user: User, user_password: str) -> dict[str, str]:
    """Cabeçalho de autorização de um usuário logado."""
    response = client.post(
        "/auth/token",
        data={"username": user.email, "password": user_password},
    )
    token = response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}
