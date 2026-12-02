"""Cálculo de custo a partir da tabela de preços.

Regra que atravessa o produto: **preço ausente produz custo nulo, nunca
zero**. Zero afirma que foi de graça; nulo afirma que não sabemos. Somar um
parcial e apresentá-lo como total entende errado as duas coisas.
"""

from decimal import ROUND_HALF_UP, Decimal

from ai_hub.db.models import Model
from ai_hub.providers.base import Usage

_MILHAO = Decimal(1_000_000)
_CASAS = Decimal("0.000001")


def compute_cost(model: Model, usage: Usage) -> Decimal | None:
    """Custo de uma chamada. Nulo quando o modelo não tem preço configurado.

    Quando o provedor informa o custo real (o OpenRouter informa), esse valor
    tem precedência — a tabela local é estimativa, a do provedor é o que será
    cobrado.
    """
    if usage.provider_cost_usd is not None:
        return Decimal(str(usage.provider_cost_usd)).quantize(_CASAS, ROUND_HALF_UP)

    if model.price_in_per_mtok is None or model.price_out_per_mtok is None:
        return None

    entrada = Decimal(usage.tokens_in) / _MILHAO * model.price_in_per_mtok
    saida = Decimal(usage.tokens_out) / _MILHAO * model.price_out_per_mtok
    return (entrada + saida).quantize(_CASAS, ROUND_HALF_UP)


def total_cost(custos: list[Decimal | None]) -> Decimal | None:
    """Soma de custos de spans.

    Se **qualquer** parcela for desconhecida, o total é desconhecido. Um
    somatório parcial exibido como "o custo" subestima, e decisão de orçamento
    tomada sobre número subestimado é pior que decisão tomada sem número.
    """
    if not custos:
        return Decimal(0)
    conhecidos: list[Decimal] = []
    for custo in custos:
        if custo is None:
            return None
        conhecidos.append(custo)
    return sum(conhecidos, Decimal(0))
