"""Scheduler de rotinas (ADR-0015).

Processo singleton: adquire um `pg_advisory_lock` e, enquanto for líder,
varre rotinas vencidas, enfileira e recalcula `next_run_at`. Réplicas extras
ficam em espera e assumem sozinhas se o líder cair — é assim que sobrevivemos
a um restart sem disparo duplicado nem lacuna.

Na F0 o laço está completo e observável, mas a tabela `routines` só existe na
F5: até lá a varredura é um no-op que prova a eleição de líder e a cadência.
"""

import asyncio
import contextlib
import signal
from types import FrameType

from sqlalchemy import text

from ai_hub.clients.redis import close_redis, get_redis
from ai_hub.config import get_settings
from ai_hub.db.session import dispose_engine, get_sessionmaker
from ai_hub.logging import configure_logging, get_logger

log = get_logger(__name__)
_stop = asyncio.Event()


def _request_stop(signum: int, _frame: FrameType | None) -> None:
    log.info("sinal recebido, encerrando", signal=signal.Signals(signum).name)
    _stop.set()


async def _scan_due_routines() -> int:
    """Enfileira rotinas vencidas. Implementado na F5; aqui prova a cadência."""
    return 0


async def run() -> None:
    configure_logging()
    settings = get_settings()
    session_factory = get_sessionmaker()
    interval = settings.scheduler_poll_interval_s

    log.info("scheduler iniciando", poll_interval_s=interval, lock_key=settings.scheduler_lock_key)

    leader = False
    lock_session = None
    try:
        while not _stop.is_set():
            if not leader:
                lock_session = session_factory()
                await lock_session.__aenter__()
                acquired = (
                    await lock_session.execute(
                        text("select pg_try_advisory_lock(:k)"),
                        {"k": settings.scheduler_lock_key},
                    )
                ).scalar_one()
                if acquired:
                    leader = True
                    log.info("assumiu liderança")
                else:
                    await lock_session.__aexit__(None, None, None)
                    lock_session = None
                    log.debug("outra réplica lidera; aguardando")
                    with contextlib.suppress(TimeoutError):
                        await asyncio.wait_for(_stop.wait(), timeout=interval)
                    continue

            try:
                enqueued = await _scan_due_routines()
                if enqueued:
                    log.info("rotinas enfileiradas", count=enqueued)
                # Marca de vida observável mesmo sem rotinas (F0).
                await get_redis().set("ai-hub:scheduler:heartbeat", "ok", ex=interval * 3)
            except Exception:
                log.exception("falha na varredura; mantendo o laço")

            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(_stop.wait(), timeout=interval)
    finally:
        if lock_session is not None:
            with contextlib.suppress(Exception):
                await lock_session.execute(
                    text("select pg_advisory_unlock(:k)"), {"k": settings.scheduler_lock_key}
                )
                await lock_session.__aexit__(None, None, None)
        await close_redis()
        await dispose_engine()
        log.info("scheduler encerrado")


def main() -> None:
    signal.signal(signal.SIGTERM, _request_stop)
    signal.signal(signal.SIGINT, _request_stop)
    asyncio.run(run())


if __name__ == "__main__":
    main()
