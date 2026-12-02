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

from ai_hub.providers.openrouter import DEFAULT_BASE_URL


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


async def fetch_anthropic_models(
    api_key: str, *, base_url: str | None = None, timeout_s: float = 30.0
) -> list[ModelSpec]:
    """Consulta o catálogo da própria Anthropic.

    Devolve identificador e nome. **Não** devolve preço nem janela de contexto:
    esses campos ficam nulos e precisam ser preenchidos na tela de provedores —
    e aparecem como "—" até então, nunca como zero.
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
        return specs
    finally:
        await client.close()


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
    """Modelos semeados para provedores que não publicam catálogo."""
    return ANTHROPIC_MODELS if kind == "anthropic" else ()


__all__ = [
    "ANTHROPIC_MODELS",
    "ModelSpec",
    "fetch_anthropic_models",
    "fetch_openrouter_models",
    "models_for_provider_kind",
    "parse_openrouter_models",
]
