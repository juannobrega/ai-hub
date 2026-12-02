"""Escolha de modelo no catálogo real.

O catálogo não traz nota de qualidade — nenhum traz. O que ele traz é
**preço**, e dentro da linha de um fornecedor o preço é um proxy razoável de
capacidade: o modelo mais caro da família é o mais capaz. Entre fornecedores
o proxy é mais fraco, mas continua informativo.

Daí a escolha por faixa em vez de por extremo: "o mais barato que atende" é
falsa economia quando a tarefa pede raciocínio, e "o mais caro por garantia"
é uma decisão de custo que ninguém tomou conscientemente.
"""

from collections.abc import Sequence
from enum import StrEnum

from ai_hub.db.models import Model


class Tier(StrEnum):
    ECONOMY = "economy"
    """O mais barato que atende. Para classificar, extrair, rotear."""
    BALANCED = "balanced"
    """Faixa intermediária. O padrão: erra pouco sem custar caro."""
    PREMIUM = "premium"
    """Faixa alta. Só quando a tarefa realmente exige raciocínio."""


# Posição relativa na lista ordenada por preço, do mais barato ao mais caro.
_PERCENTIL: dict[Tier, float] = {
    Tier.ECONOMY: 0.0,
    Tier.BALANCED: 0.55,
    Tier.PREMIUM: 0.85,
}


def tier_for(capability_needs: Sequence[str]) -> Tier:
    """Traduz as capacidades pedidas pela arquitetura numa faixa de preço."""
    pedidas = {c.lower() for c in capability_needs}
    if "low_cost" in pedidas or "low_latency" in pedidas:
        return Tier.ECONOMY
    if "reasoning" in pedidas:
        return Tier.PREMIUM
    return Tier.BALANCED


def eligible(
    models: Sequence[Model], capability_needs: Sequence[str], *, needs_tools: bool
) -> list[Model]:
    """Filtra por capacidade dura — a que o catálogo sabe responder."""
    pedidas = {c.lower() for c in capability_needs}

    def atende(m: Model) -> bool:
        if needs_tools and not m.supports_tools:
            return False
        if "vision" in pedidas and not m.supports_vision:
            return False
        return not ("long_context" in pedidas and (m.context_window or 0) < 150_000)

    return [m for m in models if atende(m)]


def by_price(models: Sequence[Model]) -> list[Model]:
    """Do mais barato ao mais caro. Sem preço vai para o fim: não dá para
    prever custo com ele, e previsibilidade é o ponto."""
    return sorted(
        models,
        key=lambda m: (
            1 if m.price_in_per_mtok is None else 0,
            float(m.price_in_per_mtok or 0),
            m.model_ref,
        ),
    )


def pick(models: Sequence[Model], tier: Tier) -> Model:
    """Escolhe o modelo na faixa pedida."""
    ordenados = by_price(models)
    if not ordenados:
        raise ValueError("nenhum modelo candidato")
    posicao = round(_PERCENTIL[tier] * (len(ordenados) - 1))
    indice = min(len(ordenados) - 1, posicao)
    return ordenados[indice]


def pick_fallback(models: Sequence[Model], escolhido: Model) -> list[Model]:
    """Um fallback, de preferência de **outro provedor**.

    Indisponibilidade costuma ser do caminho, não do modelo: um fallback no
    mesmo provedor cai junto com o primário.
    """
    outros = [m for m in by_price(models) if m.id != escolhido.id]
    de_outro = [m for m in outros if m.provider_id != escolhido.provider_id]
    return (de_outro or outros)[:1]
