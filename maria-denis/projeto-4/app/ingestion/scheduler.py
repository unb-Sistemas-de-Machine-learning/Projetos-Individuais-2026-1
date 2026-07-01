"""
AGENDADOR DE POLLING CONTÍNUO
===============================
Usa APScheduler (BackgroundScheduler) para rodar o pipeline em
intervalos configuráveis sem precisar de cron externo nem de um
servidor de filas. Adequado para a entrega de prova de conceito.

Limitações documentadas (ver README, seção "Limitações conhecidas"):
- Estado do agendador não sobrevive a reinicializações do processo.
- Sem retry automático em falhas de rede; erros são logados e o
  próximo ciclo tenta de novo.
- Para produção real, substituir por Celery + Redis ou GitHub Actions
  agendado — ver ADR-0005.
"""

from __future__ import annotations

import logging

from apscheduler.schedulers.background import BackgroundScheduler

logger = logging.getLogger(__name__)


def iniciar_agendador(
    funcao_pipeline: callable,
    intervalo_horas: int = 24,
) -> BackgroundScheduler:
    """Registra `funcao_pipeline` para rodar a cada `intervalo_horas` horas.

    Retorna o scheduler já iniciado. Chamar `scheduler.shutdown()` para parar.

    Args:
        funcao_pipeline: Callable sem argumentos que executa um ciclo do pipeline.
        intervalo_horas: Período de polling em horas (padrão: 24).
    """
    scheduler = BackgroundScheduler()
    scheduler.add_job(
        _executar_com_log,
        "interval",
        hours=intervalo_horas,
        args=[funcao_pipeline],
        id="pipeline_polling",
        replace_existing=True,
    )
    scheduler.start()
    logger.info("Agendador iniciado — próxima execução em %d hora(s).", intervalo_horas)
    return scheduler


def _executar_com_log(funcao_pipeline: callable) -> None:
    try:
        funcao_pipeline()
    except Exception:
        logger.exception("Erro durante ciclo de polling do pipeline.")
