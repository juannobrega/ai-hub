"""Worker Arq.

Filas separadas por classe de trabalho (ADR-0015): uma reindexação grande não
pode atrasar a rotina das 7h. A fila é escolhida por variável de ambiente, de
modo que o mesmo container sirva a qualquer fila — basta subir mais réplicas
apontando para filas diferentes.
"""

import os
from typing import Any

from arq.connections import RedisSettings

from ai_hub.clients.redis import close_redis
from ai_hub.config import get_settings
from ai_hub.db.session import dispose_engine
from ai_hub.logging import configure_logging, get_logger
from ai_hub.pipeline.job import executar_pipeline

log = get_logger(__name__)

QUEUES = ("routines", "ingestion", "evals", "maintenance", "pipelines")
QUEUE_NAME = os.getenv("WORKER_QUEUE", "routines")


async def ping(ctx: dict[str, Any]) -> str:
    """Job de verificação: prova que o enfileiramento funciona ponta a ponta."""
    log.info("job ping", job_id=ctx.get("job_id"), queue=QUEUE_NAME)
    return "pong"


async def on_startup(ctx: dict[str, Any]) -> None:
    configure_logging()
    if QUEUE_NAME not in QUEUES:
        raise ValueError(f"WORKER_QUEUE inválida: {QUEUE_NAME!r}. Use uma de {QUEUES}.")
    log.info("worker iniciando", queue=QUEUE_NAME)


async def on_shutdown(ctx: dict[str, Any]) -> None:
    await close_redis()
    await dispose_engine()
    log.info("worker encerrado", queue=QUEUE_NAME)


def _redis_settings() -> RedisSettings:
    s = get_settings()
    pwd = s.redis_password.get_secret_value()
    return RedisSettings(
        host=s.redis_host,
        port=s.redis_port,
        password=pwd or None,
        database=s.redis_db,
        conn_timeout=5,
    )


class WorkerSettings:
    functions = [ping, executar_pipeline]  # noqa: RUF012 - contrato do Arq
    queue_name = f"arq:{QUEUE_NAME}"
    on_startup = on_startup
    on_shutdown = on_shutdown
    max_jobs = int(os.getenv("WORKER_MAX_JOBS", "10"))
    job_timeout = int(os.getenv("WORKER_JOB_TIMEOUT", "900"))
    keep_result = 3600
    health_check_interval = 30

    @staticmethod
    def redis_settings() -> RedisSettings:
        return _redis_settings()


# Arq aceita RedisSettings como atributo de classe; resolvemos na importação
# para que a configuração venha de Settings e não de variáveis soltas.
WorkerSettings.redis_settings = _redis_settings()  # type: ignore[assignment]
