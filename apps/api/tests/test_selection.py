"""Escolha de modelo por faixa.

O catálogo não tem nota de qualidade; tem preço. Estes testes fixam como o
preço é usado como proxy, que é a parte que alguém vai querer revisar.
"""

from decimal import Decimal
from uuid import uuid4

import pytest

from ai_hub.db.models import Model
from ai_hub.pipeline.selection import (
    Tier,
    by_price,
    eligible,
    pick,
    pick_fallback,
    tier_for,
)


def modelo(
    ref: str,
    preco: float | None,
    *,
    tools: bool = True,
    vision: bool = False,
    contexto: int = 200_000,
    provider: object = None,
) -> Model:
    return Model(
        id=uuid4(),
        provider_id=provider or uuid4(),
        model_ref=ref,
        display_name=ref,
        modality="chat",
        context_window=contexto,
        supports_tools=tools,
        supports_vision=vision,
        price_in_per_mtok=Decimal(str(preco)) if preco is not None else None,
        enabled=True,
    )


CATALOGO = [
    modelo("barato", 0.10),
    modelo("medio", 1.00),
    modelo("caro", 3.00),
    modelo("caríssimo", 15.00),
]


class TestFaixa:
    def test_economy_pega_o_mais_barato(self) -> None:
        assert pick(CATALOGO, Tier.ECONOMY).model_ref == "barato"

    def test_premium_nao_pega_necessariamente_o_mais_caro(self) -> None:
        # "Premium" é faixa alta, não teto. O mais caro de um catálogo pode
        # ser um modelo de nicho, e escolhê-lo por reflexo multiplica a conta.
        escolhido = pick(CATALOGO, Tier.PREMIUM)
        assert escolhido.model_ref in ("caro", "caríssimo")

    def test_balanced_fica_no_meio(self) -> None:
        escolhido = pick(CATALOGO, Tier.BALANCED)
        assert escolhido.model_ref in ("medio", "caro")

    def test_catalogo_de_um_modelo_nao_quebra(self) -> None:
        unico = [modelo("so-esse", 2.0)]
        for faixa in Tier:
            assert pick(unico, faixa).model_ref == "so-esse"

    def test_sem_candidato_falha_explicitamente(self) -> None:
        with pytest.raises(ValueError, match="nenhum modelo"):
            pick([], Tier.BALANCED)


class TestOrdenacao:
    def test_sem_preco_vai_para_o_fim(self) -> None:
        # Não porque seja ruim: porque não dá para prever custo com ele, e
        # previsibilidade é o ponto da faixa.
        lista = by_price([modelo("sem-preco", None), modelo("caro", 9.0)])
        assert [m.model_ref for m in lista] == ["caro", "sem-preco"]


class TestCapacidade:
    def test_filtra_quem_nao_suporta_ferramenta(self) -> None:
        catalogo = [modelo("sem-tools", 0.1, tools=False), modelo("com-tools", 2.0)]
        aptos = eligible(catalogo, [], needs_tools=True)
        assert [m.model_ref for m in aptos] == ["com-tools"]

    def test_filtra_por_visao(self) -> None:
        catalogo = [modelo("texto", 0.1), modelo("multimodal", 2.0, vision=True)]
        aptos = eligible(catalogo, ["vision"], needs_tools=False)
        assert [m.model_ref for m in aptos] == ["multimodal"]

    def test_filtra_por_contexto_longo(self) -> None:
        catalogo = [modelo("curto", 0.1, contexto=8_000), modelo("longo", 2.0)]
        aptos = eligible(catalogo, ["long_context"], needs_tools=False)
        assert [m.model_ref for m in aptos] == ["longo"]


class TestTraducaoDeCapacidade:
    def test_reasoning_pede_faixa_alta(self) -> None:
        assert tier_for(["reasoning"]) is Tier.PREMIUM

    def test_baixo_custo_vence_raciocinio(self) -> None:
        # Pedir barato E raciocínio é contraditório; barato é o pedido
        # explícito de quem configura, e ganha.
        assert tier_for(["reasoning", "low_cost"]) is Tier.ECONOMY

    def test_padrao_e_equilibrado(self) -> None:
        assert tier_for([]) is Tier.BALANCED
        assert tier_for(["tools"]) is Tier.BALANCED


class TestFallback:
    def test_prefere_outro_provedor(self) -> None:
        # Indisponibilidade costuma ser do caminho, não do modelo: fallback no
        # mesmo provedor cai junto com o primário.
        p1, p2 = uuid4(), uuid4()
        escolhido = modelo("primario", 1.0, provider=p1)
        catalogo = [
            escolhido,
            modelo("mesmo-provedor", 1.2, provider=p1),
            modelo("outro-provedor", 5.0, provider=p2),
        ]
        assert [m.model_ref for m in pick_fallback(catalogo, escolhido)] == ["outro-provedor"]

    def test_sem_outro_provedor_usa_o_que_tem(self) -> None:
        p1 = uuid4()
        escolhido = modelo("primario", 1.0, provider=p1)
        catalogo = [escolhido, modelo("irmao", 2.0, provider=p1)]
        assert [m.model_ref for m in pick_fallback(catalogo, escolhido)] == ["irmao"]

    def test_catalogo_de_um_nao_tem_fallback(self) -> None:
        unico = modelo("sozinho", 1.0)
        assert pick_fallback([unico], unico) == []
