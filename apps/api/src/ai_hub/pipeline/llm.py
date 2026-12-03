"""Chamada de LLM com saída estruturada, para as etapas do pipeline.

Três cuidados que não são óbvios:

1. **A etapa escolhe o modelo barato por padrão.** Classificar intenção e
   extrair requisitos não precisa do modelo mais caro do catálogo, e são
   dezenas de chamadas por agente criado.
2. **A saída é validada contra o schema Pydantic da etapa.** O provedor
   garante JSON; quem garante que é *este* JSON é a validação aqui. Se o
   modelo devolver algo fora do contrato, a etapa falha com mensagem útil em
   vez de propagar um dicionário meio preenchido.
3. **A chamada passa pela cadeia de fallback**, como a do runtime. Durante a
   validação do fluxo de evolução, um pipeline morreu na quinta etapa com
   `402` da OpenRouter — crédito acabado — tendo a Anthropic configurada,
   saudável e com prioridade maior, porque esta função chamava o provedor
   resolvido diretamente. Criar um agente são dezenas de chamadas; sem
   cadeia, qualquer tropeço de um provedor joga fora o que já foi gasto.
"""

import json
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, TypeVar
from uuid import UUID

from pydantic import BaseModel, ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from ai_hub.db.models import Model
from ai_hub.domain.catalog import SEM_MODELO, models_in_service
from ai_hub.logging import get_logger
from ai_hub.pipeline.selection import Tier, pick
from ai_hub.providers.base import ChatRequest, Message
from ai_hub.providers.errors import ProviderError
from ai_hub.providers.execution import (
    Candidate,
    ChainExhaustedError,
    execute_chat,
    resolve_chain,
)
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
    candidatos = await models_in_service(session, workspace_id)
    if not candidatos:
        raise StepLLMError(SEM_MODELO)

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
    workspace_id: UUID,
    model: Model,
    output_type: type[R],
    system: str,
    user: str,
) -> LLMResult[R]:
    """Pede uma saída no formato de `output_type` e a valida.

    O modelo escolhido pela etapa entra à frente da cadeia; os demais
    provedores habilitados ficam de rede de segurança atrás dele.
    """
    schema = output_type.model_json_schema()

    def build(candidato: Candidate) -> ChatRequest:
        # `max_tokens` acompanha o candidato: o teto de saída de um haiku não
        # é o de um sonnet, e fixar o do primário estoura no fallback.
        teto = candidato.model.max_output_tokens or MAX_OUTPUT_TOKENS
        return ChatRequest(
            model_ref=candidato.model.model_ref,
            system=f"{system}\n\n{_instruction(schema)}",
            messages=[Message.user(user)],
            max_tokens=min(MAX_OUTPUT_TOKENS, teto),
            response_schema=schema,
            cache_system=True,
        )

    chain = await resolve_chain(session, workspace_id, start_model_id=model.id)
    try:
        resultado = await execute_chat(chain, build)
    except ChainExhaustedError as exc:
        raise StepLLMError(_falha_da_cadeia(exc)) from exc
    except ProviderError as exc:
        raise StepLLMError(f"{exc.kind}: {exc.message}") from exc

    response = resultado.response
    usado = resultado.candidate.model
    if resultado.used_fallback:
        log.warning(
            "etapa respondida por fallback",
            pedido=model.model_ref,
            usado=usado.model_ref,
            tentativas=len(resultado.attempts),
        )

    # Truncamento precisa ser dito pelo nome: o sintoma é "JSON inválido", e
    # quem lê isso vai procurar erro de formatação em vez de aumentar o teto.
    if response.finish_reason == "length":
        teto = min(MAX_OUTPUT_TOKENS, usado.max_output_tokens or MAX_OUTPUT_TOKENS)
        raise StepLLMError(
            f"A resposta foi cortada no limite de {teto} tokens de saída antes "
            "de o JSON fechar. O artefato desta etapa é grande demais para o "
            "teto atual."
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
        model_ref=response.model_ref or usado.model_ref,
        tokens_in=response.usage.tokens_in,
        tokens_out=response.usage.tokens_out,
        # Preço do modelo que de fato respondeu, não do que foi pedido: com
        # fallback entre tiers os dois diferem por uma ordem de grandeza.
        cost=compute_cost(usado, response.usage),
    )


def _falha_da_cadeia(exc: ChainExhaustedError) -> str:
    """Mensagem que nomeia cada candidato e o motivo — "a cadeia falhou" não
    diz se o problema é crédito, credencial ou modelo inexistente."""
    partes = [f"{t.candidate_label}: {t.error_kind} — {t.error_message}" for t in exc.attempts]
    return "Nenhum provedor atendeu. " + (" | ".join(partes) if partes else "Cadeia vazia.")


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
