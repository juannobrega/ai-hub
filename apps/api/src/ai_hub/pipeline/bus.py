"""Barramento de eventos do pipeline, sobre Redis Streams.

Existe porque a execução saiu da conexão HTTP e foi para o worker: quem
produz os eventos agora é outro processo, e a interface precisa de um lugar
para lê-los.

**Stream e não pub/sub.** Pub/sub entrega apenas a quem está conectado no
instante da publicação. O pipeline leva minutos, e quem abre a tela dois
segundos depois de iniciar perderia o começo; quem recarrega a página perde
tudo o que já passou. Com stream, a leitura começa do primeiro evento e
alcança o presente — a mesma tela serve para acompanhar ao vivo e para
reabrir depois, sem código diferente para cada caso.

O stream expira sozinho: é registro de acompanhamento, não fonte da verdade.
A verdade está nas etapas e nos artefatos do banco, e é de lá que a interface
lê o estado final.
"""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from typing import Any
from uuid import UUID

from ai_hub.clients.redis import get_redis
from ai_hub.logging import get_logger

log = get_logger(__name__)

TTL_S = 24 * 3600
"""O suficiente para alguém voltar no dia seguinte e ver o que aconteceu."""

MAX_EVENTOS = 2000
"""Teto por pipeline. Uma volta de otimização longa produz centenas de
eventos; o teto impede que um pipeline patológico encha a memória do Redis."""

FIM = "__fim__"
"""Marca o encerramento. Sem ela, quem lê não distingue "acabou" de "ainda
não chegou o próximo evento" e fica pendurado até o tempo limite."""


def _chave(pipeline_id: UUID) -> str:
    return f"pipeline:eventos:{pipeline_id}"


async def publish(pipeline_id: UUID, evento: dict[str, Any]) -> None:
    redis = get_redis()
    chave = _chave(pipeline_id)
    await redis.xadd(
        chave,
        {"payload": json.dumps(evento, ensure_ascii=False, default=str)},
        maxlen=MAX_EVENTOS,
        approximate=True,
    )
    await redis.expire(chave, TTL_S)


async def close(pipeline_id: UUID) -> None:
    """Fecha o stream. Idempotente de propósito: o worker chama no caminho
    feliz e no `finally`, e fechar duas vezes não pode quebrar nada."""
    await publish(pipeline_id, {"type": FIM})


async def subscribe(
    pipeline_id: UUID, *, block_ms: int = 15_000, idle_limit: int = 20
) -> AsyncIterator[dict[str, Any]]:
    """Lê do começo e segue acompanhando.

    `idle_limit` leituras vazias seguidas encerram a assinatura: o worker pode
    ter morrido sem fechar o stream, e um gerador pendurado para sempre
    segura uma conexão HTTP e um cliente Redis por pipeline morto.
    """
    redis = get_redis()
    chave = _chave(pipeline_id)
    ultimo = "0-0"
    ocioso = 0

    while True:
        resposta = await redis.xread({chave: ultimo}, count=100, block=block_ms)
        if not resposta:
            ocioso += 1
            if ocioso >= idle_limit:
                log.warning("assinatura encerrada por ociosidade", pipeline=str(pipeline_id))
                return
            continue

        ocioso = 0
        for _, entradas in resposta:
            for entrada_id, campos in entradas:
                ultimo = entrada_id
                bruto = campos.get("payload")
                if not bruto:
                    continue
                try:
                    evento = json.loads(bruto)
                except json.JSONDecodeError:
                    log.warning("evento ilegível no stream", pipeline=str(pipeline_id))
                    continue
                if evento.get("type") == FIM:
                    return
                yield evento


async def exists(pipeline_id: UUID) -> bool:
    """Se há stream, alguém já executou este pipeline — informação que
    distingue "nunca começou" de "começou e terminou"."""
    return bool(await get_redis().exists(_chave(pipeline_id)))
