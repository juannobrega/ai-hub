"""Resolução de modelo em adapter configurado.

Fluxo (doc de provedores §4):

    model_id (uuid)
      → models (model_ref, limites, preço)
        → providers (kind, base_url, credential_id)
          → credentials (backend, ref) → cofre → cliente instanciado

O cliente fica em cache por provedor, com uma impressão digital da
configuração: editar base_url ou trocar credencial invalida o cache sozinho.
Sem isso, alterar o provedor na UI não teria efeito até reiniciar o processo.
"""

import hashlib
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ai_hub.config import get_settings
from ai_hub.db.models import Model, Provider
from ai_hub.logging import get_logger
from ai_hub.providers.anthropic import AnthropicProvider
from ai_hub.providers.base import ChatProvider
from ai_hub.providers.errors import ProviderError, ProviderErrorKind
from ai_hub.providers.openrouter import (
    DEFAULT_BASE_URL,
    OPENAI_BASE_URL,
    OpenAICompatibleProvider,
    OpenAIProvider,
    OpenRouterProvider,
)
from ai_hub.security.secrets import SecretNotFoundError, resolve_credential

log = get_logger(__name__)

KINDS = ("anthropic", "openrouter", "openai", "openai_compatible")


@dataclass(frozen=True, slots=True)
class ResolvedModel:
    provider: ChatProvider
    model: Model
    provider_row: Provider


class ProviderRegistry:
    def __init__(self) -> None:
        self._clients: dict[UUID, tuple[str, ChatProvider]] = {}

    # ─── Construção ─────────────────────────────────────────────────────────

    @staticmethod
    def _fingerprint(provider: Provider, api_key: str) -> str:
        raw = f"{provider.kind}|{provider.base_url}|{provider.config}|{api_key}"
        return hashlib.sha256(raw.encode()).hexdigest()[:16]

    def _api_key_for(self, provider: Provider) -> str:
        if provider.credential is None:
            raise ProviderError(
                ProviderErrorKind.AUTH_FAILED,
                f"O provedor '{provider.slug}' não tem credencial associada. "
                "Configure-a em Configurações → Provedores.",
                provider=provider.slug,
            )
        try:
            return resolve_credential(provider.credential)
        except SecretNotFoundError as exc:
            raise ProviderError(
                ProviderErrorKind.AUTH_FAILED,
                str(exc),
                provider=provider.slug,
            ) from exc

    def build(self, provider: Provider) -> ChatProvider:
        """Instancia (ou reaproveita) o adapter de um provedor."""
        api_key = self._api_key_for(provider)
        fingerprint = self._fingerprint(provider, api_key)

        cached = self._clients.get(provider.id)
        if cached is not None and cached[0] == fingerprint:
            return cached[1]

        config = provider.config if isinstance(provider.config, dict) else {}
        raw_timeout = config.get("timeout_s")
        timeout_s = float(raw_timeout) if isinstance(raw_timeout, int | float | str) else 120.0
        settings = get_settings()

        def _texto(valor: object) -> str | None:
            """Config vem de JSONB: só string não vazia vale como cabeçalho."""
            return valor.strip() or None if isinstance(valor, str) else None

        client: ChatProvider
        match provider.kind:
            case "anthropic":
                client = AnthropicProvider(
                    api_key,
                    base_url=provider.base_url,
                    timeout_s=timeout_s,
                )
            case "openrouter":
                client = OpenRouterProvider(
                    api_key,
                    base_url=provider.base_url or DEFAULT_BASE_URL,
                    timeout_s=timeout_s,
                    app_url=settings.app_base_url,
                    app_title=settings.app_name,
                )
            case "openai":
                client = OpenAIProvider(
                    api_key,
                    base_url=provider.base_url or OPENAI_BASE_URL,
                    timeout_s=timeout_s,
                    organization=_texto(config.get("organization")),
                    project=_texto(config.get("project")),
                )
            case "openai_compatible":
                if not provider.base_url:
                    raise ProviderError(
                        ProviderErrorKind.INVALID_REQUEST,
                        f"O provedor '{provider.slug}' é compatível com OpenAI e "
                        "exige uma URL base.",
                        provider=provider.slug,
                    )
                client = OpenAICompatibleProvider(
                    api_key,
                    slug=provider.slug,
                    base_url=provider.base_url,
                    timeout_s=timeout_s,
                )
            case _:
                raise ProviderError(
                    ProviderErrorKind.INVALID_REQUEST,
                    f"Tipo de provedor desconhecido: '{provider.kind}'. "
                    f"Suportados: {', '.join(KINDS)}.",
                    provider=provider.slug,
                )

        self._clients[provider.id] = (fingerprint, client)
        return client

    # ─── Resolução ──────────────────────────────────────────────────────────

    async def resolve(
        self, session: AsyncSession, model_id: UUID, *, require_enabled: bool = True
    ) -> ResolvedModel:
        model = await session.get(Model, model_id)
        if model is None:
            raise ProviderError(
                ProviderErrorKind.MODEL_NOT_FOUND,
                f"Modelo {model_id} não existe no catálogo.",
                provider="-",
            )
        provider = await session.get(Provider, model.provider_id)
        if provider is None:  # pragma: no cover - FK garante
            raise ProviderError(
                ProviderErrorKind.MODEL_NOT_FOUND,
                "Modelo órfão: provedor inexistente.",
                provider="-",
            )

        if require_enabled:
            # Mensagens distintas de propósito: "desabilitado" e "não existe"
            # levam a ações diferentes de quem está depurando.
            if not provider.enabled or provider.archived_at is not None:
                raise ProviderError(
                    ProviderErrorKind.INVALID_REQUEST,
                    f"O provedor '{provider.slug}' está desabilitado.",
                    provider=provider.slug,
                    model_ref=model.model_ref,
                )
            if not model.enabled:
                raise ProviderError(
                    ProviderErrorKind.INVALID_REQUEST,
                    f"O modelo '{model.model_ref}' não está habilitado no "
                    f"provedor '{provider.slug}'.",
                    provider=provider.slug,
                    model_ref=model.model_ref,
                )

        return ResolvedModel(provider=self.build(provider), model=model, provider_row=provider)

    async def enabled_models(
        self, session: AsyncSession, workspace_id: UUID, *, modality: str = "chat"
    ) -> list[Model]:
        stmt = (
            select(Model)
            .join(Provider, Provider.id == Model.provider_id)
            .where(
                Provider.workspace_id == workspace_id,
                Provider.enabled.is_(True),
                Provider.archived_at.is_(None),
                Model.enabled.is_(True),
                Model.modality == modality,
                Model.deprecated_at.is_(None),
            )
            .order_by(Provider.slug, Model.display_name)
        )
        return list((await session.execute(stmt)).scalars())

    async def close(self) -> None:
        for _, client in self._clients.values():
            await client.close()
        self._clients.clear()

    def invalidate(self, provider_id: UUID | None = None) -> None:
        if provider_id is None:
            self._clients.clear()
        else:
            self._clients.pop(provider_id, None)


registry = ProviderRegistry()

__all__ = ["KINDS", "ProviderRegistry", "ResolvedModel", "registry"]
