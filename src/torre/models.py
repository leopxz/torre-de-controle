from datetime import datetime, time

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Index,
    SmallInteger,
    String,
    Text,
    Time,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from torre.db import Base


class Automation(Base):
    """Tabela de automações cadastradas na Torre."""

    __tablename__ = "automations"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    description: Mapped[str | None] = mapped_column(String(500))
    platform: Mapped[str] = mapped_column(String(30))
    heartbeat_interval_min: Mapped[int]
    # Minutos de trabalho manual que cada execução com sucesso poupa (uma estimativa).
    # server_default: as linhas que já existem recebem 0 quando a coluna é criada.
    minutes_saved_per_run: Mapped[int] = mapped_column(default=0, server_default="0")
    # Janela de operação: em que dias e horários a automação deve rodar. Fora dela, o tempo
    # não conta para o atraso. Dias: segunda = 0 ... domingo = 6 (como datetime.weekday()).
    active_days: Mapped[list[int]] = mapped_column(
        ARRAY(SmallInteger),
        default=lambda: [0, 1, 2, 3, 4, 5, 6],
        server_default="{0,1,2,3,4,5,6}",
    )
    # Horário de Brasília. window_end nulo = até a meia-noite (o fim do dia).
    window_start: Mapped[time] = mapped_column(Time, default=time(0), server_default="00:00")
    window_end: Mapped[time | None] = mapped_column(Time)
    active: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
    )


class Run(Base):
    """Tabela de execuções: cada vez que uma automação roda."""

    __tablename__ = "runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    automation_id: Mapped[int] = mapped_column(
        ForeignKey("automations.id", ondelete="CASCADE"),
        index=True,
    )
    status: Mapped[str] = mapped_column(String(20))
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
    )
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error_message: Mapped[str | None] = mapped_column(Text)


class User(Base):
    """Tabela de pessoas que acessam a Torre."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True)
    full_name: Mapped[str] = mapped_column(String(100))
    password_hash: Mapped[str] = mapped_column(String(255))
    # "admin" faz tudo; "viewer" só consulta (painel e API de leitura).
    role: Mapped[str] = mapped_column(String(20), default="admin", server_default="admin")
    is_active: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
    )


class ApiKey(Base):
    """Chaves de acesso dos robôs: cada uma pertence a uma automação."""

    __tablename__ = "api_keys"

    id: Mapped[int] = mapped_column(primary_key=True)
    automation_id: Mapped[int] = mapped_column(
        ForeignKey("automations.id", ondelete="CASCADE"),
        index=True,
    )
    name: Mapped[str] = mapped_column(String(100))
    prefix: Mapped[str] = mapped_column(String(16))
    key_hash: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
    )
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Incident(Base):
    """Problemas detectados pelo vigia: no máximo um aberto por automação, com início e fim."""

    __tablename__ = "incidents"
    __table_args__ = (
        # O banco garante a regra: só um incidente ABERTO (closed_at nulo) por automação.
        Index(
            "uq_incidents_one_open_per_automation",
            "automation_id",
            unique=True,
            postgresql_where=text("closed_at IS NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    automation_id: Mapped[int] = mapped_column(
        ForeignKey("automations.id", ondelete="CASCADE"),
        index=True,
    )
    kind: Mapped[str] = mapped_column(String(20))  # "late" (atrasada) ou "failing" (falhando)
    opened_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Preenchidos no Passo 3, quando os e-mails de abertura e de encerramento forem enviados.
    notified_open_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    notified_close_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
