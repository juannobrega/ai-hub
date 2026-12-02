"""Chamada de LLM com saída estruturada, para as etapas do pipeline.

Dois cuidados que não são óbvios:

1. **A etapa escolhe o modelo barato por padrão.** Classificar intenção e
   extrair requisitos não precisa do modelo mais caro do catálogo, e são
   dezenas de chamadas por agente criado.
2. **A saída é validada contra o schema Pydantic da etapa.** O provedor
   garante JSON; quem garante que é *este* JSON é a validação aqui. Se o
   modelo devolver algo fora do contrato, a etapa falha com mensagem útil em
   vez de propagar um dicionário meio preenchido.
"""

import json
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, TypeVar
from uuid import UUID

from pydantic import BaseModel, ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ai_hub.db.models import Model, Provider
from ai_hub.logging import get_logger
from ai_hub.pipeline.selection import Tier, pick
from ai_hub.providers.base import ChatRequest, Message
from ai_hub.providers.errors import ProviderError
from ai_hub.providers.registry import registry
from ai_hub.runtime.costs import compute_cost

log = get_logger(__name__)

T = TypeVar("T", bound=BaseModel)

MAX_OUTPUT_TOKENS = 8192
"""Artefato de etapa é JSON estruturado e pode ser longo — requisitos com
pressupostos e perguntas facilmente passam de 2 mil tokens. Teto curto corta
o JSON no meio e queima a chamada inteira."""


class StepLLMError(Exception):
    """O modelo não produziu uma saída utilizável para esta etapa."""


@dataclass(slots=True)
class LLMResult[R: BaseModel]:
    value: R
    model_ref: str
    tokens_in: int
    tokens_out: int
    cost: Decimal | None


async def pick_worker_model(
    session: AsyncSession, workspace_id: UUID, *, tier: Tier = Tier.BALANCED
) -> Model:
    """Escolhe o modelo que roda as etapas do pipeline.

    Faixa intermediária por padrão, não a mais barata. A qualidade do agente
    gerado é limitada pela qualidade de quem o projeta: economizar aqui sai
    caro na forma de prompt ruim, requisito mal entendido e rodadas de
    otimização que não convergem — e cada rodada é mais uma dúzia de chamadas.
    """
    candidatos = list(
        (
            await session.execute(
                select(Model)
                .join(Provider, Provider.id == Model.provider_id)
                .where(
                    Provider.workspace_id == workspace_id,
                    Provider.enabled.is_(True),
                    Provider.archived_at.is_(None),
                    Model.enabled.is_(True),
                    Model.deprecated_at.is_(None),
                    Model.modality == "chat",
                )
            )
        ).scalars()
    )
    if not candidatos:
        raise StepLLMError(
            "Nenhum modelo habilitado. Configure um provedor e habilite ao menos "
            "um modelo em Configurações → Provedores."
        )

    # Saída estruturada é o que as etapas usam; modelo sem suporte a
    # ferramentas costuma ser pior nisso, então preferimos quem suporta.
    com_tools = [m for m in candidatos if m.supports_tools] or candidatos
    return pick(com_tools, tier)


def _instruction(schema: dict[str, Any]) -> str:
    return (
        "Responda exclusivamente com um JSON válido que satisfaça o schema "
        "abaixo. Não escreva nada fora do JSON.\n\n"
        f"{json.dumps(schema, ensure_ascii=False, indent=2)}"
    )


async def structured_call[R: BaseModel](
    session: AsyncSession,
    *,
    model: Model,
    output_type: type[R],
    system: str,
    user: str,
) -> LLMResult[R]:
    """Pede uma saída no formato de `output_type` e a valida."""
    resolved = await registry.resolve(session, model.id)
    schema = output_type.model_json_schema()

    request = ChatRequest(
        model_ref=model.model_ref,
        system=f"{system}\n\n{_instruction(schema)}",
        messages=[Message.user(user)],
        max_tokens=min(MAX_OUTPUT_TOKENS, model.max_output_tokens or MAX_OUTPUT_TOKENS),
        response_schema=schema,
        cache_system=True,
    )

    try:
        response = await resolved.provider.chat(request)
    except ProviderError as exc:
        raise StepLLMError(f"{exc.kind}: {exc.message}") from exc

    # Truncamento precisa ser dito pelo nome: o sintoma é "JSON inválido", e
    # quem lê isso vai procurar erro de formatação em vez de aumentar o teto.
    if response.finish_reason == "length":
        raise StepLLMError(
            f"A resposta foi cortada no limite de {request.max_tokens} tokens de "
            "saída antes de o JSON fechar. O artefato desta etapa é grande "
            "demais para o teto atual."
        )

    texto = (response.text or "").strip()
    if not texto:
        raise StepLLMError("O modelo devolveu uma resposta vazia.")

    try:
        bruto = json.loads(_strip_fence(texto))
    except json.JSONDecodeError as exc:
        raise StepLLMError(
            f"O modelo não devolveu JSON válido: {exc}. Trecho: {texto[:200]}"
        ) from exc

    try:
        valor = output_type.model_validate(bruto)
    except ValidationError as exc:
        # A mensagem precisa dizer *qual campo* saiu errado — é o que permite
        # ajustar a instrução da etapa em vez de adivinhar.
        problemas = "; ".join(
            f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in exc.errors()[:5]
        )
        raise StepLLMError(f"Saída fora do contrato da etapa — {problemas}") from exc

    return LLMResult(
        value=valor,
        model_ref=response.model_ref or model.model_ref,
        tokens_in=response.usage.tokens_in,
        tokens_out=response.usage.tokens_out,
        cost=compute_cost(model, response.usage),
    )


def _strip_fence(texto: str) -> str:
    """Remove cerca de código, que alguns modelos acrescentam mesmo com schema."""
    if not texto.startswith("```"):
        return texto
    linhas = texto.splitlines()
    if linhas and linhas[0].startswith("```"):
        linhas = linhas[1:]
    if linhas and linhas[-1].strip() == "```":
        linhas = linhas[:-1]
    return "\n".join(linhas)
