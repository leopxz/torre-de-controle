"""Vigia de silêncio: confere a saúde de todas as automações, uma rodada por minuto.

Uso:
    uv run python -m torre.vigia            # roda sem parar (Ctrl+C para encerrar)
    uv run python -m torre.vigia --uma-vez  # faz uma rodada só e sai

Roda num processo separado da API, de propósito: se a API tivesse vários processos,
cada um rodaria o seu vigia, e os alertas sairiam em dobro.
"""

import logging
import sys
import time

from torre.db import SessionLocal
from torre.repositories.dashboard import SqlAlchemyDashboardRepository
from torre.repositories.incidents import SqlAlchemyIncidentRepository
from torre.services.watcher import WatcherService, WatchResult

INTERVALO_SEGUNDOS = 60

logger = logging.getLogger("torre.vigia")


def rodada() -> WatchResult:
    """Uma conferência completa: abre e encerra incidentes."""
    with SessionLocal() as session:
        service = WatcherService(
            monitoring=SqlAlchemyDashboardRepository(session),
            incidents=SqlAlchemyIncidentRepository(session),
        )
        resultado = service.check()
        for incidente in resultado.opened:
            logger.warning(
                "Incidente aberto: automação %s (%s)", incidente.automation_id, incidente.kind
            )
        for incidente in resultado.closed:
            logger.info(
                "Incidente encerrado: automação %s (%s)", incidente.automation_id, incidente.kind
            )
    return resultado


def main() -> None:
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    if "--uma-vez" in sys.argv[1:]:
        rodada()
        return

    logger.info("Vigia iniciado: uma rodada a cada %s segundos.", INTERVALO_SEGUNDOS)
    try:
        while True:
            try:
                rodada()
            except Exception:
                # Uma rodada com problema (o banco reiniciando, por exemplo) não pode matar o vigia.
                logger.exception("Falha na rodada do vigia. Nova tentativa na próxima rodada.")
            time.sleep(INTERVALO_SEGUNDOS)
    except KeyboardInterrupt:
        logger.info("Vigia encerrado.")


if __name__ == "__main__":
    main()
