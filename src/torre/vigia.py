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
from torre.notifiers import build_notifier
from torre.repositories.dashboard import SqlAlchemyDashboardRepository
from torre.repositories.incidents import SqlAlchemyIncidentRepository
from torre.services.alerts import AlertService, Notifier
from torre.services.watcher import WatcherService
from torre.settings import get_settings

INTERVALO_SEGUNDOS = 60

logger = logging.getLogger("torre.vigia")


def rodada(notifier: Notifier) -> None:
    """Uma conferência completa: abre e encerra incidentes, depois avisa o que mudou."""
    with SessionLocal() as session:
        monitoring = SqlAlchemyDashboardRepository(session)
        incidents = SqlAlchemyIncidentRepository(session)

        resultado = WatcherService(monitoring=monitoring, incidents=incidents).check()
        for incidente in resultado.opened:
            logger.warning(
                "Incidente aberto: automação %s (%s)", incidente.automation_id, incidente.kind
            )
        for incidente in resultado.closed:
            logger.info(
                "Incidente encerrado: automação %s (%s)", incidente.automation_id, incidente.kind
            )

        alertas = AlertService(
            store=incidents,
            directory=monitoring,
            notifier=notifier,
            panel_url=get_settings().panel_url,
        )
        try:
            resumo = alertas.notify_pending()
        except Exception:
            # Nada foi marcado como avisado: tudo volta na próxima rodada.
            logger.exception("Falha ao enviar o alerta. Nova tentativa na próxima rodada.")
            return
        if resumo.sent:
            logger.info(
                "Alerta enviado: %s problema(s) novo(s), %s resolvido(s).",
                len(resumo.opened),
                len(resumo.closed),
            )


def main() -> None:
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    notifier = build_notifier(get_settings())
    logger.info("Canal de alerta: %s", get_settings().alert_channel)

    if "--uma-vez" in sys.argv[1:]:
        rodada(notifier)
        return

    logger.info("Vigia iniciado: uma rodada a cada %s segundos.", INTERVALO_SEGUNDOS)
    try:
        while True:
            try:
                rodada(notifier)
            except Exception:
                # Uma rodada com problema (o banco reiniciando, por exemplo) não pode matar o vigia.
                logger.exception("Falha na rodada do vigia. Nova tentativa na próxima rodada.")
            time.sleep(INTERVALO_SEGUNDOS)
    except KeyboardInterrupt:
        logger.info("Vigia encerrado.")


if __name__ == "__main__":
    main()
