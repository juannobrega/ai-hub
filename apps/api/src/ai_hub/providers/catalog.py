"""Catálogo de modelos.

Os dois provedores em uso expõem catálogo, e **o catálogo do provedor sempre
tem precedência sobre lista escrita à mão**:

- **OpenRouter** publica modelos, janela de contexto, preço e capacidades num
  endpoint público — dá para sincronizar sem chave.
- **Anthropic** expõe `models.list()` no SDK, que exige chave e devolve os
  identificadores e nomes, mas **não** preço nem janela de contexto.

`ANTHROPIC_MODELS` existe apenas como *bootstrap* para o caso de ainda não
haver chave, e é o único ponto deste código que envelhece sozinho — na
verificação de 2026-12-02 o catálogo do OpenRouter já listava famílias
(`claude-opus-5.5`, `claude-sonnet-5.5`, `claude-haiku-5.5`, `claude-fable-5.2`)
mais novas que esta lista. Sincronize assim que houver chave.

Em todos os caminhos, **modelo novo entra desabilitado**: ninguém passa a usar
em produção algo que não foi revisado.
"""

from dataclasses import dataclass, field
from typing import Any

import httpx

from ai_hub.logging import get_logger
from ai_hub.providers.openrouter import DEFAULT_BASE_URL

log = get_logger(__name__)


@dataclass(slots=True)
class ModelSpec:
    """Descrição de um modelo, independente de provedor."""

    model_ref: str
    display_name: str
    family: str | None = None
    modality: str = "chat"
    context_window: int | None = None
    max_output_tokens: int | None = None
    supports_tools: bool = False
    supports_vision: bool = False
    supports_streaming: bool = True
    price_in_per_mtok: float | None = None
    price_out_per_mtok: float | None = None
    embedding_dim: int | None = None
    extra: dict[str, Any] = field(default_factory=dict)


# ─── Anthropic: bootstrap sem chave ─────────────────────────────────────────
# Usado só quando não há credencial para consultar `models.list()`. Sem preço
# de propósito: preço inventado é pior que preço ausente, porque o dashboard de
# custo passaria a mentir com aparência de precisão. O `None` aparece como "—"
# na UI e pede revisão explícita.

ANTHROPIC_MODELS: tuple[ModelSpec, ...] = (
    ModelSpec(
        model_ref="claude-opus-5",
        display_name="Claude Opus 5",
        family="claude",
        context_window=200_000,
        max_output_tokens=64_000,
        supports_tools=True,
        supports_vision=True,
    ),
    ModelSpec(
        model_ref="claude-sonnet-5",
        display_name="Claude Sonnet 5",
        family="claude",
        context_window=200_000,
        max_output_tokens=64_000,
        supports_tools=True,
        supports_vision=True,
    ),
    ModelSpec(
        model_ref="claude-fable-5-1",
        display_name="Claude Fable 5.1",
        family="claude",
        context_window=200_000,
        max_output_tokens=32_000,
        supports_tools=True,
        supports_vision=True,
    ),
    ModelSpec(
        model_ref="claude-haiku-4-5-20251001",
        display_name="Claude Haiku 4.5",
        family="claude",
        context_window=200_000,
        max_output_tokens=32_000,
        supports_tools=True,
        supports_vision=True,
    ),
)


# ─── OpenRouter: sincronização ──────────────────────────────────────────────


def _price_per_mtok(raw: Any) -> float | None:
    """O OpenRouter informa preço **por token**; o Hub trabalha por milhão.

    Preço ausente ou zero vira `None`, não `0.0`: zero mentiria no dashboard de
    custo, e "não configurado" é informação diferente de "de graça".
    """
    if raw in (None, "", "0", "-1"):
        return None
    try:
        value = float(raw)
    except (TypeError, ValueError):
        return None
    return value * 1_000_000 if value > 0 else None


def parse_openrouter_models(payload: dict[str, Any]) -> list[ModelSpec]:
    """Converte a resposta de `GET /models` em especificações.

    Função pura, para ser testável contra um payload real capturado — o formato
    do catálogo é de terceiro e muda sem aviso.
    """
    specs: list[ModelSpec] = []

    for entry in payload.get("data") or []:
        model_ref = entry.get("id")
        if not isinstance(model_ref, str) or not model_ref:
            continue

        architecture = entry.get("architecture") or {}
        inputs = architecture.get("input_modalities") or []
        modality_text = architecture.get("modality") or ""
        parameters = entry.get("supported_parameters") or []
        top = entry.get("top_provider") or {}
        pricing = entry.get("pricing") or {}

        # Catálogo de chat: modelo que não produz texto não serve de agente.
        outputs = architecture.get("output_modalities") or []
        if outputs and "text" not in outputs:
            continue

        context = entry.get("context_length") or top.get("context_length")
        specs.append(
            ModelSpec(
                model_ref=model_ref,
                display_name=entry.get("name") or model_ref,
                family=model_ref.split("/", 1)[0] if "/" in model_ref else None,
                modality="chat",
                context_window=int(context) if context else None,
                max_output_tokens=(
                    int(top["max_completion_tokens"]) if top.get("max_completion_tokens") else None
                ),
                supports_tools="tools" in parameters,
                supports_vision="image" in inputs or "image" in modality_text,
                supports_streaming=True,
                price_in_per_mtok=_price_per_mtok(pricing.get("prompt")),
                price_out_per_mtok=_price_per_mtok(pricing.get("completion")),
                extra={
                    "modality": modality_text,
                    "supported_parameters": parameters[:30],
                },
            )
        )

    return specs


def normalize_model_key(model_ref: str) -> str:
    """Chave de comparação entre catálogos de fornecedores diferentes.

    O mesmo modelo aparece como `claude-opus-5-5` na Anthropic e
    `anthropic/claude-opus-5.5` no OpenRouter. Normaliza removendo o
    namespace, igualando separadores e descartando o sufixo de data, que só a
    Anthropic usa.
    """
    key = model_ref.split("/", 1)[-1].lower().replace(".", "-")
    partes = key.split("-")
    # Sufixo de data (claude-haiku-4-5-20251001) não distingue o modelo.
    if partes and len(partes[-1]) == 8 and partes[-1].isdigit():
        partes = partes[:-1]
    return "-".join(partes)


def price_index(specs: list[ModelSpec]) -> dict[str, tuple[float | None, float | None]]:
    """Índice de preços por chave normalizada, para referência cruzada."""
    return {
        normalize_model_key(spec.model_ref): (spec.price_in_per_mtok, spec.price_out_per_mtok)
        for spec in specs
        if spec.price_in_per_mtok is not None
    }


def apply_reference_prices(
    specs: list[ModelSpec], prices: dict[str, tuple[float | None, float | None]]
) -> int:
    """Preenche preço ausente a partir de um catálogo de referência.

    Existe porque o `models.list` da Anthropic **não informa preço**, e sem
    preço o painel de custo mostra "—" em toda execução. O catálogo público do
    OpenRouter publica o preço de lista dos mesmos modelos, então serve de
    referência — é evidência, não chute.

    O modelo marcado assim registra a origem em `extra.price_source`, para que
    ninguém confunda preço referenciado com preço confirmado no contrato.
    """
    preenchidos = 0
    for spec in specs:
        if spec.price_in_per_mtok is not None:
            continue
        referencia = prices.get(normalize_model_key(spec.model_ref))
        if referencia is None:
            continue
        spec.price_in_per_mtok, spec.price_out_per_mtok = referencia
        spec.extra = {**spec.extra, "price_source": "openrouter-reference"}
        preenchidos += 1
    return preenchidos


async def fetch_anthropic_models(
    api_key: str,
    *,
    base_url: str | None = None,
    timeout_s: float = 30.0,
    with_reference_prices: bool = True,
) -> list[ModelSpec]:
    """Consulta o catálogo da própria Anthropic.

    O `models.list` devolve identificador e nome — **não** devolve preço nem
    janela de contexto. O preço é então referenciado do catálogo público do
    OpenRouter, que lista os mesmos modelos; o que não casar fica nulo e
    aparece como "—", nunca como zero.
    """
    import anthropic

    client = anthropic.AsyncAnthropic(
        api_key=api_key, base_url=base_url, timeout=timeout_s, max_retries=1
    )
    try:
        specs: list[ModelSpec] = []
        seeded = {m.model_ref: m for m in ANTHROPIC_MODELS}
        async for model in client.models.list(limit=100):
            model_ref = getattr(model, "id", None)
            if not model_ref:
                continue
            base = seeded.get(model_ref)
            specs.append(
                ModelSpec(
                    model_ref=model_ref,
                    display_name=getattr(model, "display_name", None) or model_ref,
                    family="claude",
                    modality="chat",
                    # Enriquece com o que já sabemos; o resto fica nulo e
                    # visível como pendente de revisão.
                    context_window=base.context_window if base else None,
                    max_output_tokens=base.max_output_tokens if base else None,
                    supports_tools=True,
                    supports_vision=True,
                    supports_streaming=True,
                    price_in_per_mtok=base.price_in_per_mtok if base else None,
                    price_out_per_mtok=base.price_out_per_mtok if base else None,
                    extra={"source": "anthropic.models.list"},
                )
            )
    finally:
        await client.close()

    # Preço: a Anthropic não o informa, e sem ele o painel de custo fica mudo.
    # O catálogo público do OpenRouter lista os mesmos modelos com preço.
    if with_reference_prices:
        try:
            referencia = await fetch_openrouter_models(timeout_s=timeout_s)
            preenchidos = apply_reference_prices(specs, price_index(referencia))
            if preenchidos:
                log.info("preços referenciados do OpenRouter", modelos=preenchidos)
        except Exception as exc:  # noqa: BLE001 - referência é melhoria, não requisito
            log.warning("catálogo de referência indisponível", erro=str(exc)[:160])

    return specs


async def fetch_openrouter_models(
    *, base_url: str = DEFAULT_BASE_URL, api_key: str | None = None, timeout_s: float = 30.0
) -> list[ModelSpec]:
    """Busca o catálogo. O endpoint é público — a chave é opcional."""
    headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
    async with httpx.AsyncClient(timeout=timeout_s) as client:
        response = await client.get(f"{base_url}/models", headers=headers)
    response.raise_for_status()
    return parse_openrouter_models(response.json())


def models_for_provider_kind(kind: str) -> tuple[ModelSpec, ...]:
    """Modelos semeados para provedores que não publicam catálogo útil."""
    if kind == "anthropic":
        return ANTHROPIC_MODELS
    if kind == "openai":
        return OPENAI_MODELS
    return ()


OPENAI_BASE_URL = "https://api.openai.com/v1"


__all__ = [
    "ANTHROPIC_MODELS",
    "OPENAI_BASE_URL",
    "OPENAI_MODELS",
    "ModelSpec",
    "apply_reference_prices",
    "fetch_anthropic_models",
    "fetch_openai_models",
    "fetch_openrouter_models",
    "models_for_provider_kind",
    "normalize_model_key",
    "parse_openai_models",
    "parse_openrouter_models",
    "price_index",
]


# ─── OpenAI ─────────────────────────────────────────────────────────────────
#
# A API da OpenAI lista os modelos em `GET /v1/models`, mas devolve só id,
# dono e data de criação — nada de preço, janela de contexto ou suporte a
# ferramenta. Sem esses campos o catálogo não serve para escolher modelo nem
# para apurar custo, e custo desconhecido contamina todo o monitoramento.
#
# Por isso a lista abaixo: ela traz o que a API não traz, e a sincronização
# cruza as duas — o que a API lista e não está aqui entra sem preço e
# aparece marcado como tal, em vez de entrar com preço inventado.
OPENAI_MODELS: tuple[ModelSpec, ...] = (
    ModelSpec(
        model_ref="gpt-5.2",
        display_name="GPT-5.2",
        family="gpt-5",
        context_window=400_000,
        max_output_tokens=128_000,
        supports_tools=True,
        supports_vision=True,
        price_in_per_mtok=1.25,
        price_out_per_mtok=10.0,
    ),
    ModelSpec(
        model_ref="gpt-5.2-mini",
        display_name="GPT-5.2 mini",
        family="gpt-5",
        context_window=400_000,
        max_output_tokens=128_000,
        supports_tools=True,
        supports_vision=True,
        price_in_per_mtok=0.25,
        price_out_per_mtok=2.0,
    ),
    ModelSpec(
        model_ref="gpt-5.1",
        display_name="GPT-5.1",
        family="gpt-5",
        context_window=400_000,
        max_output_tokens=128_000,
        supports_tools=True,
        supports_vision=True,
        price_in_per_mtok=1.25,
        price_out_per_mtok=10.0,
    ),
    ModelSpec(
        model_ref="gpt-5-mini",
        display_name="GPT-5 mini",
        family="gpt-5",
        context_window=400_000,
        max_output_tokens=128_000,
        supports_tools=True,
        supports_vision=True,
        price_in_per_mtok=0.25,
        price_out_per_mtok=2.0,
    ),
    ModelSpec(
        model_ref="gpt-5-nano",
        display_name="GPT-5 nano",
        family="gpt-5",
        context_window=400_000,
        max_output_tokens=128_000,
        supports_tools=True,
        supports_vision=True,
        price_in_per_mtok=0.05,
        price_out_per_mtok=0.40,
    ),
    ModelSpec(
        model_ref="gpt-4.1",
        display_name="GPT-4.1",
        family="gpt-4",
        context_window=1_047_576,
        max_output_tokens=32_768,
        supports_tools=True,
        supports_vision=True,
        price_in_per_mtok=2.0,
        price_out_per_mtok=8.0,
    ),
    ModelSpec(
        model_ref="gpt-4.1-mini",
        display_name="GPT-4.1 mini",
        family="gpt-4",
        context_window=1_047_576,
        max_output_tokens=32_768,
        supports_tools=True,
        supports_vision=True,
        price_in_per_mtok=0.40,
        price_out_per_mtok=1.60,
    ),
    ModelSpec(
        model_ref="o4-mini",
        display_name="o4-mini",
        family="o-series",
        context_window=200_000,
        max_output_tokens=100_000,
        supports_tools=True,
        supports_vision=True,
        price_in_per_mtok=1.10,
        price_out_per_mtok=4.40,
    ),
)

_OPENAI_IGNORAR = (
    "whisper",
    "tts",
    "dall-e",
    "embedding",
    "moderation",
    "audio",
    "realtime",
    "transcribe",
    "image",
)
"""Modelos que não são de chat. O Hub só executa `chat` hoje, e deixá-los no
catálogo faria a seleção de modelo oferecer um gerador de imagem para um
agente de texto."""


def parse_openai_models(payload: dict[str, Any]) -> list[ModelSpec]:
    """Cruza `GET /v1/models` com a tabela de referência.

    O que a API lista e a tabela conhece sai completo; o que ela lista e a
    tabela não conhece sai **sem preço**, que é diferente de sair de graça —
    o monitoramento conta essas execuções como custo não apurado.
    """
    conhecidos = {spec.model_ref: spec for spec in OPENAI_MODELS}
    achados: list[ModelSpec] = []
    vistos: set[str] = set()

    for item in payload.get("data", []):
        if not isinstance(item, dict):
            continue
        model_id = str(item.get("id", "")).strip()
        if not model_id or any(p in model_id.lower() for p in _OPENAI_IGNORAR):
            continue
        vistos.add(model_id)
        spec = conhecidos.get(model_id)
        achados.append(
            spec
            if spec
            else ModelSpec(
                model_ref=model_id,
                display_name=model_id,
                supports_tools=True,
                supports_vision=False,
            )
        )

    # Modelo da tabela que a conta não enxerga fica de fora: oferecer um
    # modelo que a credencial não alcança produz falha na primeira chamada.
    return sorted(achados, key=lambda s: s.model_ref)


async def fetch_openai_models(
    *, base_url: str = OPENAI_BASE_URL, api_key: str, timeout_s: float = 30.0
) -> list[ModelSpec]:
    """Busca o catálogo. Diferente do OpenRouter, aqui a chave é obrigatória
    e a lista reflete o que **esta conta** pode usar."""
    async with httpx.AsyncClient(timeout=timeout_s) as client:
        response = await client.get(
            f"{base_url.rstrip('/')}/models",
            headers={"Authorization": f"Bearer {api_key}"},
        )
    response.raise_for_status()
    return parse_openai_models(response.json())
