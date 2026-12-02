"""Diferença entre duas versões de um agente, em linguagem de produto.

Existe porque a linha do tempo do agente precisa responder *o que esta versão
ganhou*, e não *quem a criou*. O changelog anterior dizia "Ajustada pela
otimização do pipeline" em toda versão a partir da segunda — o que é verdade e
é inútil: três entradas idênticas na linha do tempo não contam história
nenhuma.

Tudo aqui é cálculo determinístico sobre dois snapshots. Nenhuma chamada de
modelo: o changelog é um fato sobre a configuração, e pedir a um LLM que
descreva um diff que já temos é gastar dinheiro para introduzir erro.
"""

from __future__ import annotations

import math
import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

# Palavras que não distinguem uma capacidade de outra. Sem removê-las, duas
# frases quaisquer em português já compartilham "de", "o", "para" e passam
# em qualquer limiar de semelhança.
# Já sem acento: `_normalizar` remove os acentos antes de comparar, então
# "são" escrito aqui com til nunca casaria com o token "sao".
_VAZIAS = frozenset(
    """a as ao aos o os um uma uns umas de do da dos das em no na nos nas
    por para com sem sob sobre entre e ou que quando se ser esta estar sao
    lhe seu sua seus suas este esse essa aquele aquela isso qual quais
    como mais menos muito pouco ex""".split()  # noqa: SIM905 — a forma de texto
    # mantém a lista legível; um literal de lista com 50 strings não mantém.
)

_LIMIAR_SEMELHANCA = 0.6
"""Acima disto, duas frases descrevem a mesma capacidade reescrita.

O valor importa: o pipeline de criação reusa o blueprint entre as voltas de
otimização, então as capacidades chegam **idênticas** e qualquer limiar
funciona. Já o fluxo de evolução regenera os requisitos com o modelo, e aí a
mesma capacidade volta reescrita ("Responder dúvidas sobre COBOL" →
"Esclarecer dúvidas técnicas de COBOL"). Com limiar alto demais, a linha do
tempo anuncia que o agente perdeu e ganhou a mesma capacidade; com limiar
baixo demais, capacidades de fato novas somem dentro das antigas. 0.6 é a
sobreposição de palavras significativas que separa os dois casos nos exemplos
reais do repositório — ver test_changelog.py.
"""


def _normalizar(texto: str) -> list[str]:
    """Reduz a frase a palavras significativas, sem acento e sem pontuação."""
    sem_acento = "".join(
        c for c in unicodedata.normalize("NFD", texto.lower()) if unicodedata.category(c) != "Mn"
    )
    palavras = re.findall(r"[a-z0-9]+", sem_acento)
    return [p for p in palavras if p not in _VAZIAS and len(p) > 1]


def similarity(a: str, b: str) -> float:
    """Jaccard sobre palavras significativas. Entre 0 e 1.

    Exportada porque a mesma pergunta aparece em dois lugares: "estas duas
    capacidades são a mesma reescrita?" e "este pedido já é atendido por um
    agente que existe?".
    """
    ta, tb = set(_normalizar(a)), set(_normalizar(b))
    if not ta or not tb:
        return 1.0 if ta == tb else 0.0
    return len(ta & tb) / len(ta | tb)


def build_idf(documentos: Sequence[str]) -> dict[str, float]:
    """Peso de cada palavra, pelo inverso de quantos documentos a contêm.

    Sem isto, "agente" vale o mesmo que "cobol" ao comparar um pedido com o
    catálogo — e como todo agente corporativo fala de "agente", "usuário" e
    "valor", o ruído sobe junto com o sinal. Medido no catálogo real, o caso
    relevante dava 0.308 e o irrelevante 0.20: separados por uma margem fina
    demais para confiar, e que virava empate só reescrevendo o pedido.

    Com o peso, palavra que aparece em todo agente vale ~0 e palavra de
    domínio carrega a comparação.
    """
    total = len(documentos)
    if total == 0:
        return {}
    frequencia: dict[str, int] = {}
    for doc in documentos:
        for palavra in set(_normalizar(doc)):
            frequencia[palavra] = frequencia.get(palavra, 0) + 1
    # +1 no numerador e no denominador: evita divisão por zero e impede que
    # uma palavra presente em todos os documentos chegue a peso exatamente 0,
    # o que apagaria pedidos inteiros de catálogo pequeno.
    return {palavra: math.log((total + 1) / (df + 1)) + 0.01 for palavra, df in frequencia.items()}


def coverage(pedido: str, documento: str, idf: dict[str, float] | None = None) -> float:
    """Quanto do *pedido* já está coberto pelo *documento*. Entre 0 e 1.

    Jaccard não serve para esta pergunta. Ele divide pela união, então um
    pedido de 13 palavras comparado a um agente com 7 capacidades afunda por
    diferença de tamanho, não por diferença de assunto: no catálogo real, o
    agente certo deu 0.10 de Jaccard e o errado 0.03 — separados, mas rentes
    ao chão e sem limiar utilizável entre eles.

    Com `idf` (de `build_idf` sobre o catálogo), cada palavra do pedido pesa
    pela raridade. Sem ele, todas pesam igual — serve para comparar dois
    textos soltos, fora do contexto de um catálogo.
    """
    tp, td = set(_normalizar(pedido)), set(_normalizar(documento))
    if not tp:
        return 0.0
    if idf is None:
        return len(tp & td) / len(tp)
    # Palavra que o catálogo nunca viu é rara por definição: recebe o maior
    # peso observado, e não zero, que a faria desaparecer da conta.
    padrao = max(idf.values(), default=1.0)
    peso = {p: idf.get(p, padrao) for p in tp}
    denominador = sum(peso.values())
    if denominador == 0:
        return 0.0
    return sum(peso[p] for p in tp & td) / denominador


def matched_terms(pedido: str, documento: str, idf: dict[str, float], limite: int = 5) -> list[str]:
    """As palavras compartilhadas que mais pesaram, da mais rara para a menos.

    Existe porque a pontuação sozinha não é confiável nesta escala de
    catálogo, e mostrar o *porquê* resolve o que o número não resolve: ver
    "cobol, mainframe" e ver "valor, total" leva um segundo para distinguir,
    e nenhum limiar faz essa distinção sozinho.
    """
    comuns = set(_normalizar(pedido)) & set(_normalizar(documento))
    padrao = max(idf.values(), default=1.0)
    return sorted(comuns, key=lambda w: idf.get(w, padrao), reverse=True)[:limite]


def _parear(antes: list[str], depois: list[str]) -> tuple[list[str], list[str], list[str]]:
    """Separa em (adicionadas, removidas, reescritas).

    Reescrita é a capacidade que existe nas duas versões com texto diferente —
    informação distinta de "nova", e que merece aparecer de outro jeito na
    linha do tempo.
    """
    restantes = list(antes)
    adicionadas: list[str] = []
    reescritas: list[str] = []

    for nova in depois:
        if nova in restantes:
            restantes.remove(nova)
            continue
        parecida = max(restantes, key=lambda v: similarity(v, nova), default=None)
        if parecida is not None and similarity(parecida, nova) >= _LIMIAR_SEMELHANCA:
            restantes.remove(parecida)
            reescritas.append(nova)
        else:
            adicionadas.append(nova)

    return adicionadas, restantes, reescritas


@dataclass(frozen=True)
class Snapshot:
    """O que de uma versão importa para a linha do tempo."""

    capabilities: tuple[str, ...] = ()
    model_ref: str = ""
    fallbacks: tuple[str, ...] = ()
    tools: tuple[str, ...] = ()
    limits: dict[str, Any] = field(default_factory=dict)
    params: dict[str, Any] = field(default_factory=dict)
    prompt: str = ""


@dataclass(frozen=True)
class Diff:
    capabilities_added: tuple[str, ...] = ()
    capabilities_removed: tuple[str, ...] = ()
    capabilities_reworded: tuple[str, ...] = ()
    tools_added: tuple[str, ...] = ()
    tools_removed: tuple[str, ...] = ()
    model_from: str | None = None
    model_to: str | None = None
    fallbacks_changed: bool = False
    limits_changed: tuple[str, ...] = ()
    params_changed: tuple[str, ...] = ()
    prompt_delta_chars: int = 0
    prompt_changed: bool = False

    @property
    def empty(self) -> bool:
        """Versão que não mudou nada.

        Acontece de verdade: a volta de otimização do pipeline chegou a criar
        uma v2 idêntica à v1 em todos os campos. Versão sem mudança polui a
        linha do tempo e faz o histórico mentir sobre quantas vezes o agente
        evoluiu.
        """
        return not (
            self.capabilities_added
            or self.capabilities_removed
            or self.capabilities_reworded
            or self.tools_added
            or self.tools_removed
            or (self.model_from != self.model_to)
            or self.fallbacks_changed
            or self.limits_changed
            or self.params_changed
            or self.prompt_changed
        )


def _mudadas(antes: dict[str, Any], depois: dict[str, Any]) -> tuple[str, ...]:
    chaves = set(antes) | set(depois)
    return tuple(sorted(k for k in chaves if antes.get(k) != depois.get(k)))


def diff(antes: Snapshot | None, depois: Snapshot) -> Diff:
    """Compara duas versões. `antes` nulo significa primeira versão."""
    if antes is None:
        return Diff(
            capabilities_added=tuple(depois.capabilities),
            tools_added=tuple(depois.tools),
            model_from=None,
            model_to=depois.model_ref,
            prompt_delta_chars=len(depois.prompt),
            prompt_changed=bool(depois.prompt),
        )

    adicionadas, removidas, reescritas = _parear(
        list(antes.capabilities), list(depois.capabilities)
    )
    return Diff(
        capabilities_added=tuple(adicionadas),
        capabilities_removed=tuple(removidas),
        capabilities_reworded=tuple(reescritas),
        tools_added=tuple(t for t in depois.tools if t not in antes.tools),
        tools_removed=tuple(t for t in antes.tools if t not in depois.tools),
        model_from=antes.model_ref,
        model_to=depois.model_ref,
        fallbacks_changed=antes.fallbacks != depois.fallbacks,
        limits_changed=_mudadas(antes.limits, depois.limits),
        params_changed=_mudadas(antes.params, depois.params),
        prompt_delta_chars=len(depois.prompt) - len(antes.prompt),
        prompt_changed=antes.prompt != depois.prompt,
    )


def _lista(itens: tuple[str, ...], limite: int = 2) -> str:
    """Enumera citando no máximo dois — o resto vira contagem.

    Capacidades do pipeline passam de 100 caracteres cada; três delas inteiras
    num resumo viram um parágrafo que ninguém lê na linha do tempo.
    """
    curtos = [i if len(i) <= 60 else i[:57].rstrip() + "…" for i in itens[:limite]]
    resto = len(itens) - len(curtos)
    texto = ", ".join(f"“{c}”" for c in curtos)
    if resto > 0:
        texto += f" e mais {resto}"
    return texto


def summarize(d: Diff, *, first: bool = False) -> str:
    """Uma frase, na ordem em que as mudanças importam."""
    if first:
        n = len(d.capabilities_added)
        base = f"Primeira versão, com {n} {'capacidade' if n == 1 else 'capacidades'}"
        if d.tools_added:
            n_t = len(d.tools_added)
            base += f" e {n_t} {'ferramenta' if n_t == 1 else 'ferramentas'}"
        return base + "."
    if d.empty:
        return "Nenhuma mudança em relação à versão anterior."

    partes: list[str] = []
    if d.capabilities_added:
        partes.append(f"ganhou {_lista(d.capabilities_added)}")
    if d.capabilities_removed:
        partes.append(f"perdeu {_lista(d.capabilities_removed)}")
    if d.capabilities_reworded and not d.capabilities_added and not d.capabilities_removed:
        n = len(d.capabilities_reworded)
        partes.append(f"{n} {'capacidade reescrita' if n == 1 else 'capacidades reescritas'}")
    if d.tools_added:
        partes.append(f"ferramenta {', '.join(d.tools_added)}")
    if d.tools_removed:
        partes.append(f"sem {', '.join(d.tools_removed)}")
    if d.model_from != d.model_to and d.model_to:
        partes.append(f"modelo {d.model_from or '—'} → {d.model_to}")
    if d.fallbacks_changed:
        partes.append("cadeia de fallback alterada")
    if d.limits_changed:
        partes.append(f"limites: {', '.join(d.limits_changed)}")
    if d.params_changed:
        partes.append(f"parâmetros: {', '.join(d.params_changed)}")
    if d.prompt_changed and not partes:
        # Só vira manchete quando foi a única coisa que mudou; junto de uma
        # capacidade nova, a contagem de caracteres é ruído.
        sinal = "+" if d.prompt_delta_chars >= 0 else "-"
        partes.append(f"instruções ajustadas ({sinal}{abs(d.prompt_delta_chars)} caracteres)")

    frase = "; ".join(partes)
    return frase[0].upper() + frase[1:] + "."
