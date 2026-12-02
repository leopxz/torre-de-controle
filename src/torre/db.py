from collections.abc import Iterator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from torre.settings import get_settings


class Base(DeclarativeBase):
    """Classe base de todos os modelos (tabelas)."""


engine = create_engine(get_settings().database_url)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


def get_session() -> Iterator[Session]:
    """Abre uma sessão com o banco e garante que ela seja fechada no final."""
    with SessionLocal() as session:
        yield session
