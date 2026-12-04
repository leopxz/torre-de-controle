"""Popula o banco de DESENVOLVIMENTO com dados fictícios para ver o painel funcionando.

Uso:
    uv run python -m torre.demo            # cria as automações demo-* e as execuções delas
    uv run python -m torre.demo --remover  # apaga só as automações demo-* (e as execuções delas)
"""

import random
import sys
from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from torre.db import SessionLocal
from torre.models import Automation, Run
from torre.schemas import RunStatus

PREFIX = "demo-"

# (nome, plataforma, intervalo esperado em minutos, minutos economizados por execução)
DEMO_AUTOMATIONS = [
    ("demo-relatorio-diario", "python", 60, 20),
    ("demo-fluxo-aprovacao", "n8n", 30, 10),
    ("demo-captura-notas", "uipath", 120, 45),
    ("demo-sync-planilhas", "power_automate", 15, 5),
]

RUNS_PER_AUTOMATION = 8


def _runs_for(automation: Automation, now: datetime, rng: random.Random) -> list[Run]:
    interval = timedelta(minutes=automation.heartbeat_interval_min)
    # A sync-planilhas "parou" há 3 horas: deve aparecer como Atrasada.
    if automation.name == "demo-sync-planilhas":
        start = now - timedelta(hours=3)
    else:
        start = now - interval / 2

    runs: list[Run] = []
    for _ in range(RUNS_PER_AUTOMATION):
        failed = rng.random() < 0.15
        finished = start + timedelta(seconds=rng.randint(20, 300))
        runs.append(
            Run(
                automation_id=automation.id,
                status=RunStatus.FAILED if failed else RunStatus.SUCCEEDED,
                started_at=start,
                finished_at=finished,
                error_message="Erro fictício: tempo esgotado no sistema de teste."
                if failed
                else None,
            )
        )
        start -= interval

    # A mais recente (runs[0]) é ajustada para mostrar cada estado do painel.
    newest = runs[0]
    if automation.name == "demo-captura-notas":
        newest.status = RunStatus.FAILED
        newest.error_message = "Erro fictício: arquivo de entrada não encontrado."
    elif automation.name == "demo-fluxo-aprovacao":
        newest.status = RunStatus.RUNNING
        newest.finished_at = None
        newest.error_message = None
    else:
        newest.status = RunStatus.SUCCEEDED
        newest.error_message = None

    # Grava da mais antiga para a mais nova: o painel considera que o maior id é o mais recente.
    runs.reverse()
    return runs


def create() -> None:
    rng = random.Random(42)  # semente fixa: sempre os mesmos dados
    now = datetime.now(UTC)
    with SessionLocal() as session:
        existing = session.scalar(
            select(Automation.id).where(Automation.name.startswith(PREFIX)).limit(1)
        )
        if existing is not None:
            print("Os dados de demonstração já existem. Rode com --remover antes de criar de novo.")
            return

        for name, platform, interval, minutes_saved in DEMO_AUTOMATIONS:
            automation = Automation(
                name=name,
                description="Automação fictícia, criada só para demonstrar o painel.",
                platform=platform,
                heartbeat_interval_min=interval,
                minutes_saved_per_run=minutes_saved,
            )
            session.add(automation)
            session.flush()  # gera o id da automação sem encerrar a transação
            session.add_all(_runs_for(automation, now, rng))
        session.commit()

    total = len(DEMO_AUTOMATIONS) * RUNS_PER_AUTOMATION
    print(f"Criadas {len(DEMO_AUTOMATIONS)} automações fictícias e {total} execuções.")


def remove() -> None:
    with SessionLocal() as session:
        automations = list(
            session.scalars(select(Automation).where(Automation.name.startswith(PREFIX)))
        )
        for automation in automations:
            session.delete(automation)  # o ON DELETE CASCADE apaga as execuções e as chaves
        session.commit()
    print(f"{len(automations)} automações de demonstração removidas.")


def main() -> None:
    if "--remover" in sys.argv[1:]:
        remove()
    else:
        create()


if __name__ == "__main__":
    main()
