"""Execução do pipeline no worker.

Antes isto rodava dentro da requisição SSE, e a consequência aparecia na
primeira aba fechada: o gerador morria no meio da etapa, o registro ficava
preso em `running` para sempre e o dinheiro já gasto nas etapas anteriores
ficava inalcançável. Criar um agente leva minutos e dezenas de chamadas de
modelo — é trabalho de fila, não de requisição.

Duas proteções que o desenho exige:

1. **Trava por pipeline.** Dois workers executando o mesmo pipeline
   duplicariam versões e custo. A trava é um `SET NX` com expiração, renovada
   junto do heartbeat, de modo que um worker morto solta a trava sozinho.
2. **Heartbeat.** Sem ele, não há como distinguir um pipeline lento de um
   pipeline morto, e nenhum dos dois pode ser retomado com segurança.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from ai_hub.clients.redis import get_redis
from ai_hub.db.models import AgentPipeline
from ai_hub.db.session import get_sessionmaker
from ai_hub.logging import get_logger
from ai_hub.pipeline import bus
from ai_hub.pipeline.orchestrator import run_pipeline

log = get_logger(__name__)

SEM_SINAL = timedelta(minutes=5)
"""O mesmo limite que a API usa para decidir que um pipeline travou. Precisa
ser o mesmo nos dois lados: divergir faria a API liberar a retomada de um
pipeline que o worker ainda considera vivo."""

TRAVA_TTL_S = 120
"""Curto de propósito: um worker que morre devolve o pipeline em dois
minutos. Renovada a cada etapa, então um pipeline saudável nunca a perde."""


def _chave_trava(pipeline_id: UUID) -> str:
    return f"pipeline:trava:{pipeline_id}"


async def _tomar_trava(pipeline_id: UUID, dono: str) -> bool:
    return bool(await get_redis().set(_chave_trava(pipeline_id), dono, nx=True, ex=TRAVA_TTL_S))


async def _renovar_trava(pipeline_id: UUID, dono: str) -> None:
    redis = get_redis()
    # Só renova se ainda for nossa: renovar trava alheia é pior que perdê-la.
    if await redis.get(_chave_trava(pipeline_id)) == dono:
        await redis.expire(_chave_trava(pipeline_id), TRAVA_TTL_S)


async def _soltar_trava(pipeline_id: UUID, dono: str) -> None:
    redis = get_redis()
    if await redis.get(_chave_trava(pipeline_id)) == dono:
        await redis.delete(_chave_trava(pipeline_id))


async def liberar_trava(pipeline_id: UUID) -> bool:
    """Arranca a trava, sem perguntar de quem é.

    Só para quem já estabeleceu que o dono está morto — é o caso da retomada
    de um pipeline travado, que confere o heartbeat antes. Sem isto, um
    worker morto segura a trava por até dois minutos, o trabalho reenfileirado
    volta na hora com "em_execucao", e o pipeline fica em `queued` esperando
    alguém que não vem. Foi exatamente o que aconteceu no primeiro teste de
    recuperação.
    """
    return bool(await get_redis().delete(_chave_trava(pipeline_id)))


async def _dono_sumiu(pipeline_id: UUID) -> bool:
    """Verdadeiro quando o pipeline não dá sinal de vida há tempo demais."""
    async with get_sessionmaker()() as session:
        pipeline = await session.get(AgentPipeline, pipeline_id)
        if pipeline is None or pipeline.heartbeat_at is None:
            return True
        return datetime.now(UTC) - pipeline.heartbeat_at > SEM_SINAL


async def executar_pipeline(ctx: dict[str, Any], pipeline_id_str: str) -> str:
    """Job Arq: executa um pipeline do começo (ou de onde parou).

    O nome da função **é** o nome do job para o Arq, que registra por
    `__name__`. Renomear aqui sem renomear no `enqueue_job` enfileira um
    trabalho que nenhum worker sabe executar, e ele fica na fila em silêncio.
    """
    pipeline_id = UUID(pipeline_id_str)
    dono = str(ctx.get("job_id") or datetime.now(UTC).timestamp())

    if not await _tomar_trava(pipeline_id, dono):
        # Pode ser concorrência legítima — ou uma trava órfã de worker morto.
        # Conferir o heartbeat distingue os dois, e evita que um pipeline
        # fique parado esperando um dono que não existe mais.
        if await _dono_sumiu(pipeline_id):
            log.warning("trava órfã removida", pipeline=pipeline_id_str)
            await liberar_trava(pipeline_id)
            if not await _tomar_trava(pipeline_id, dono):
                return "em_execucao"
        else:
            log.info("pipeline já está sendo executado", pipeline=pipeline_id_str)
            return "em_execucao"

    try:
        async with get_sessionmaker()() as session:
            pipeline = (
                await session.execute(
                    select(AgentPipeline)
                    .options(selectinload(AgentPipeline.steps))
                    .where(AgentPipeline.id == pipeline_id)
                )
            ).scalar_one_or_none()
            if pipeline is None:
                await bus.publish(
                    pipeline_id, {"type": "pipeline_failed", "message": "pipeline não encontrado"}
                )
                return "inexistente"

            if pipeline.status in ("succeeded", "cancelled"):
                log.info("pipeline já terminou", pipeline=pipeline_id_str, status=pipeline.status)
                return pipeline.status

            pipeline.job_id = dono
            pipeline.heartbeat_at = datetime.now(UTC)
            await session.commit()

            try:
                async for evento in run_pipeline(session, pipeline):
                    await bus.publish(pipeline_id, evento)
                    # O heartbeat acompanha o evento: é o sinal mais barato de
                    # vida que temos, e já estamos no meio de uma transação.
                    pipeline.heartbeat_at = datetime.now(UTC)
                    await session.commit()
                    await _renovar_trava(pipeline_id, dono)
            except Exception as exc:
                log.exception("pipeline estourou", pipeline=pipeline_id_str)
                await session.rollback()
                pipeline = await session.get(AgentPipeline, pipeline_id)
                if pipeline is not None:
                    pipeline.status = "failed"
                    pipeline.error = {"kind": "crash", "message": str(exc)[:300]}
                    pipeline.finished_at = datetime.now(UTC)
                    await session.commit()
                await bus.publish(
                    pipeline_id, {"type": "pipeline_failed", "message": str(exc)[:300]}
                )
                return "falhou"

            return pipeline.status
    finally:
        # O fim do stream vem sempre, inclusive em falha: sem ele quem lê
        # fica pendurado esperando um evento que não virá.
        await bus.close(pipeline_id)
        await _soltar_trava(pipeline_id, dono)


async def enqueue(pipeline_id: UUID) -> str | None:
    """Põe o pipeline na fila. Devolve o id do trabalho.

    **Sem `_job_id` fixo.** A primeira versão usava `pipeline:{id}` como id do
    trabalho, contando com o Arq para recusar duplicatas. O efeito foi o
    oposto do pretendido: o Arq guarda o resultado por uma hora, e durante
    essa hora *toda* reenfileiragem do mesmo pipeline era recusada em
    silêncio — inclusive a retomada legítima de um pipeline travado. O
    registro voltava para `queued` e ficava lá, sem worker nenhum para pegar.

    A duplicata já é impedida pela trava em `executar_pipeline`, que é o
    mecanismo melhor dos dois: funciona entre processos, e expira sozinha
    quando o worker morre. Dois trabalhos enfileirados para o mesmo pipeline
    são inofensivos — o segundo pega a trava fechada e volta na hora.
    """
    from arq import create_pool

    from ai_hub.worker.main import _redis_settings

    pool = await create_pool(_redis_settings())
    try:
        job = await pool.enqueue_job(
            "executar_pipeline",
            str(pipeline_id),
            _queue_name="arq:pipelines",
        )
    finally:
        await pool.aclose()
    if job is None:
        log.warning("Arq recusou o enfileiramento", pipeline=str(pipeline_id))
        return None
    return job.job_id
