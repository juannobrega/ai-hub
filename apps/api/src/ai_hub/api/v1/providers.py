"""Provedores e modelos.

Provedores são recurso **global do workspace** (ADR-0011): configurados aqui
uma vez, ficam disponíveis para todos os agentes, ferramentas e bases. Criar um
agente não envolve credencial — envolve escolher um modelo já habilitado.
"""

from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, Query, status
from sqlalchemy import func, select
from sqlalchemy import update as sa_update
from sqlalchemy.exc import IntegrityError

from ai_hub.api import errors
from ai_hub.api.deps import CurrentPrincipal, Db
from ai_hub.api.v1.schemas import (
    HealthCheckResult,
    ModelOut,
    ModelUpdate,
    Page,
    ProviderCreate,
    ProviderImpact,
    ProviderOut,
    ProviderUpdate,
    SyncResult,
)
from ai_hub.db.models import AuditLog, Credential, Model, Provider
from ai_hub.logging import get_logger
from ai_hub.providers.catalog import (
    ModelSpec,
    fetch_anthropic_models,
    fetch_openrouter_models,
    models_for_provider_kind,
)
from ai_hub.providers.errors import ProviderError
from ai_hub.providers.registry import registry
from ai_hub.security.secrets import resolve_secret

router = APIRouter(tags=["provedores"])
log = get_logger(__name__)

_CAPABILITIES = {
    "anthropic": {"chat": True, "tools": True, "vision": True, "prompt_cache": True},
    "openrouter": {"chat": True, "tools": True, "vision": True, "prompt_cache": False},
    "openai_compatible": {"chat": True, "tools": True, "vision": False},
}


# ─── Serialização ───────────────────────────────────────────────────────────


async def _to_out(session: Db, provider: Provider) -> ProviderOut:
    totals = (
        await session.execute(
            select(
                func.count(),
                func.count().filter(Model.enabled.is_(True)),
            ).where(Model.provider_id == provider.id)
        )
    ).one()
    out = ProviderOut.model_validate(provider)
    out.model_count = int(totals[0])
    out.enabled_model_count = int(totals[1])
    out.credential_slug = provider.credential.slug if provider.credential else None
    return out


async def _load(session: Db, principal: CurrentPrincipal, id_or_slug: str) -> Provider:
    stmt = select(Provider).where(
        Provider.workspace_id == principal.workspace_id,
        Provider.archived_at.is_(None),
    )
    try:
        stmt = stmt.where(Provider.id == UUID(id_or_slug))
    except ValueError:
        stmt = stmt.where(Provider.slug == id_or_slug)
    provider = (await session.execute(stmt)).scalar_one_or_none()
    if provider is None:
        raise errors.not_found("Provedor", id_or_slug)
    return provider


# ─── Provedores ─────────────────────────────────────────────────────────────


@router.get("/providers", response_model=Page[ProviderOut], summary="Listar provedores")
async def list_providers(session: Db, principal: CurrentPrincipal) -> Page[ProviderOut]:
    providers = list(
        (
            await session.execute(
                select(Provider)
                .where(
                    Provider.workspace_id == principal.workspace_id,
                    Provider.archived_at.is_(None),
                )
                .order_by(Provider.slug)
            )
        ).scalars()
    )
    data = [await _to_out(session, p) for p in providers]
    return Page[ProviderOut](data=data, total=len(data))


@router.post(
    "/providers",
    response_model=ProviderOut,
    status_code=status.HTTP_201_CREATED,
    summary="Registrar provedor",
)
async def create_provider(
    payload: ProviderCreate, session: Db, principal: CurrentPrincipal
) -> ProviderOut:
    principal.require_role("platform")

    if payload.credential_id is not None:
        credential = await session.get(Credential, payload.credential_id)
        if credential is None or credential.workspace_id != principal.workspace_id:
            raise errors.not_found("Credencial", str(payload.credential_id))
    if payload.kind == "openai_compatible" and not payload.base_url:
        raise errors.conflict(
            "Provedor compatível com OpenAI exige URL base — é o que o distingue "
            "de um provedor conhecido."
        )

    provider = Provider(
        workspace_id=principal.workspace_id,
        slug=payload.slug,
        kind=payload.kind,
        display_name=payload.display_name,
        base_url=payload.base_url,
        credential_id=payload.credential_id,
        capabilities=_CAPABILITIES.get(payload.kind, {}),
        config=payload.config,
        enabled=payload.enabled,
    )
    session.add(provider)
    try:
        await session.flush()
    except IntegrityError as exc:
        await session.rollback()
        raise errors.conflict(f"Já existe um provedor com o slug '{payload.slug}'.") from exc

    session.add(
        AuditLog(
            workspace_id=principal.workspace_id,
            actor_kind=principal.kind,
            actor_id=principal.user_id,
            action="provider.create",
            resource_kind="provider",
            resource_id=provider.id,
            after={"slug": provider.slug, "kind": provider.kind},
        )
    )
    await session.commit()
    await session.refresh(provider)
    return await _to_out(session, provider)


@router.get("/providers/{id_or_slug}", response_model=ProviderOut, summary="Detalhar provedor")
async def get_provider(id_or_slug: str, session: Db, principal: CurrentPrincipal) -> ProviderOut:
    return await _to_out(session, await _load(session, principal, id_or_slug))


@router.patch("/providers/{id_or_slug}", response_model=ProviderOut, summary="Atualizar provedor")
async def update_provider(
    id_or_slug: str, payload: ProviderUpdate, session: Db, principal: CurrentPrincipal
) -> ProviderOut:
    principal.require_role("platform")
    provider = await _load(session, principal, id_or_slug)
    before = {
        "base_url": provider.base_url,
        "enabled": provider.enabled,
        "credential_id": str(provider.credential_id) if provider.credential_id else None,
    }

    changes = payload.model_dump(exclude_unset=True)
    for field, value in changes.items():
        setattr(provider, field, value)

    session.add(
        AuditLog(
            workspace_id=principal.workspace_id,
            actor_kind=principal.kind,
            actor_id=principal.user_id,
            action="provider.update",
            resource_kind="provider",
            resource_id=provider.id,
            before=before,
            after={k: (str(v) if isinstance(v, UUID) else v) for k, v in changes.items()},
        )
    )
    await session.commit()
    # Credencial ou URL podem ter mudado: o cliente em cache precisa cair.
    registry.invalidate(provider.id)
    await session.refresh(provider)
    return await _to_out(session, provider)


@router.get(
    "/providers/{id_or_slug}/impact",
    response_model=ProviderImpact,
    summary="Quem quebra se este provedor for desabilitado",
)
async def provider_impact(
    id_or_slug: str, session: Db, principal: CurrentPrincipal
) -> ProviderImpact:
    provider = await _load(session, principal, id_or_slug)
    enabled_models = (
        await session.execute(
            select(func.count())
            .select_from(Model)
            .where(Model.provider_id == provider.id, Model.enabled.is_(True))
        )
    ).scalar_one()
    # Agentes e rotinas entram nesta contagem quando existirem (F1/F5).
    return ProviderImpact(enabled_models=int(enabled_models))


@router.post(
    "/providers/{id_or_slug}/health-check",
    response_model=HealthCheckResult,
    summary="Testar conexão",
)
async def health_check(
    id_or_slug: str, session: Db, principal: CurrentPrincipal
) -> HealthCheckResult:
    principal.require_role("platform", "operator")
    provider = await _load(session, principal, id_or_slug)
    now = datetime.now(UTC)

    try:
        client = registry.build(provider)
        detail = await client.health()  # type: ignore[attr-defined]
        provider.health_status = "ok"
    except ProviderError as exc:
        provider.health_status = "down"
        detail = f"{exc.kind}: {exc.message}"
    except Exception as exc:  # noqa: BLE001 - sonda relata, não propaga
        provider.health_status = "down"
        detail = f"erro inesperado: {str(exc)[:200]}"

    provider.health_detail = detail
    provider.health_checked_at = now
    await session.commit()

    log.info(
        "health check de provedor",
        provider=provider.slug,
        status=provider.health_status,
    )
    return HealthCheckResult(
        status="ok" if provider.health_status == "ok" else "down",
        detail=detail,
        checked_at=now,
    )


# ─── Sincronização de catálogo ──────────────────────────────────────────────


async def _specs_for(provider: Provider) -> tuple[list[ModelSpec], str]:
    """Catálogo do provedor tem precedência sobre lista escrita à mão."""
    match provider.kind:
        case "openrouter":
            specs = await fetch_openrouter_models(
                base_url=provider.base_url or "https://openrouter.ai/api/v1"
            )
            return specs, "catálogo público do OpenRouter"
        case "anthropic":
            if provider.credential is not None:
                try:
                    api_key = resolve_secret(provider.credential.backend, provider.credential.ref)
                    specs = await fetch_anthropic_models(api_key, base_url=provider.base_url)
                    return specs, "models.list da Anthropic"
                except Exception as exc:  # noqa: BLE001
                    log.warning(
                        "catálogo da Anthropic indisponível; usando bootstrap",
                        erro=str(exc)[:200],
                    )
            return (
                list(models_for_provider_kind("anthropic")),
                "lista de bootstrap (sem credencial utilizável) — "
                "sincronize de novo quando a chave estiver configurada",
            )
        case _:
            return [], "este tipo de provedor não publica catálogo"


@router.post(
    "/providers/{id_or_slug}/sync-models",
    response_model=SyncResult,
    summary="Sincronizar catálogo de modelos",
)
async def sync_models(id_or_slug: str, session: Db, principal: CurrentPrincipal) -> SyncResult:
    principal.require_role("platform")
    provider = await _load(session, principal, id_or_slug)

    try:
        specs, source = await _specs_for(provider)
    except Exception as exc:
        raise errors.ProblemError(
            type_="provider-catalog-unavailable",
            title="Catálogo indisponível",
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Não foi possível obter o catálogo de '{provider.slug}': {str(exc)[:200]}",
        ) from exc

    existing = {
        m.model_ref: m
        for m in (
            await session.execute(select(Model).where(Model.provider_id == provider.id))
        ).scalars()
    }

    created = updated = 0
    for spec in specs:
        row = existing.get(spec.model_ref)
        if row is None:
            session.add(
                Model(
                    provider_id=provider.id,
                    model_ref=spec.model_ref,
                    display_name=spec.display_name,
                    family=spec.family,
                    modality=spec.modality,
                    context_window=spec.context_window,
                    max_output_tokens=spec.max_output_tokens,
                    supports_tools=spec.supports_tools,
                    supports_vision=spec.supports_vision,
                    supports_streaming=spec.supports_streaming,
                    price_in_per_mtok=(
                        Decimal(str(spec.price_in_per_mtok))
                        if spec.price_in_per_mtok is not None
                        else None
                    ),
                    price_out_per_mtok=(
                        Decimal(str(spec.price_out_per_mtok))
                        if spec.price_out_per_mtok is not None
                        else None
                    ),
                    embedding_dim=spec.embedding_dim,
                    # Modelo novo entra DESABILITADO: ninguém passa a usar em
                    # produção algo que não foi revisado.
                    enabled=False,
                    metadata_=spec.extra,
                )
            )
            created += 1
            continue

        # Atualiza o que o catálogo é autoridade; preserva o que foi editado à
        # mão (enabled, is_default) e preço já preenchido quando o catálogo não
        # informa — sobrescrever com None apagaria curadoria.
        row.display_name = spec.display_name
        row.context_window = spec.context_window or row.context_window
        row.max_output_tokens = spec.max_output_tokens or row.max_output_tokens
        row.supports_tools = spec.supports_tools
        row.supports_vision = spec.supports_vision
        if spec.price_in_per_mtok is not None:
            row.price_in_per_mtok = Decimal(str(spec.price_in_per_mtok))
        if spec.price_out_per_mtok is not None:
            row.price_out_per_mtok = Decimal(str(spec.price_out_per_mtok))
        row.metadata_ = spec.extra
        updated += 1

    session.add(
        AuditLog(
            workspace_id=principal.workspace_id,
            actor_kind=principal.kind,
            actor_id=principal.user_id,
            action="provider.sync_models",
            resource_kind="provider",
            resource_id=provider.id,
            after={"created": created, "updated": updated, "source": source},
        )
    )
    await session.commit()

    return SyncResult(
        created=created,
        updated=updated,
        total_in_catalog=len(specs),
        detail=f"Fonte: {source}. Modelos novos entram desabilitados.",
    )


# ─── Modelos ────────────────────────────────────────────────────────────────


@router.get("/models", response_model=Page[ModelOut], summary="Listar modelos")
async def list_models(
    session: Db,
    principal: CurrentPrincipal,
    provider: str | None = Query(default=None, description="Slug do provedor"),
    modality: str = Query(default="chat"),
    enabled: bool | None = Query(default=None),
    q: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
) -> Page[ModelOut]:
    stmt = (
        select(Model, Provider.slug)
        .join(Provider, Provider.id == Model.provider_id)
        .where(
            Provider.workspace_id == principal.workspace_id,
            Provider.archived_at.is_(None),
            Model.modality == modality,
        )
        .order_by(Provider.slug, Model.display_name)
        .limit(limit)
    )
    if provider:
        stmt = stmt.where(Provider.slug == provider)
    if enabled is not None:
        stmt = stmt.where(Model.enabled.is_(enabled))
    if q:
        pattern = f"%{q.lower()}%"
        stmt = stmt.where(
            func.lower(Model.model_ref).like(pattern) | func.lower(Model.display_name).like(pattern)
        )

    rows = (await session.execute(stmt)).all()
    data = []
    for model, provider_slug in rows:
        out = ModelOut.model_validate(model)
        out.provider_slug = provider_slug
        data.append(out)

    total = (
        await session.execute(
            select(func.count())
            .select_from(Model)
            .join(Provider, Provider.id == Model.provider_id)
            .where(
                Provider.workspace_id == principal.workspace_id,
                Model.modality == modality,
            )
        )
    ).scalar_one()
    return Page[ModelOut](data=data, total=int(total))


@router.patch("/models/{model_id}", response_model=ModelOut, summary="Atualizar modelo")
async def update_model(
    model_id: UUID, payload: ModelUpdate, session: Db, principal: CurrentPrincipal
) -> ModelOut:
    principal.require_role("platform")
    model = await session.get(Model, model_id)
    if model is None:
        raise errors.not_found("Modelo", str(model_id))
    provider = await session.get(Provider, model.provider_id)
    if provider is None or provider.workspace_id != principal.workspace_id:
        raise errors.not_found("Modelo", str(model_id))

    changes = payload.model_dump(exclude_unset=True)

    if changes.get("enabled") and not provider.enabled:
        raise errors.conflict(
            f"O provedor '{provider.slug}' está desabilitado. Habilite o provedor antes do modelo."
        )

    for field, value in changes.items():
        if field in ("price_in_per_mtok", "price_out_per_mtok") and value is not None:
            setattr(model, field, Decimal(str(value)))
        else:
            setattr(model, field, value)

    # Só um padrão por workspace: o wizard de criação de agente pré-seleciona
    # exatamente um modelo, e dois padrões tornariam a escolha arbitrária.
    if changes.get("is_default"):
        await session.execute(
            sa_update(Model)
            .where(
                Model.id != model.id,
                Model.provider_id.in_(
                    select(Provider.id).where(Provider.workspace_id == principal.workspace_id)
                ),
            )
            .values(is_default=False)
        )

    session.add(
        AuditLog(
            workspace_id=principal.workspace_id,
            actor_kind=principal.kind,
            actor_id=principal.user_id,
            action="model.update",
            resource_kind="model",
            resource_id=model.id,
            after=changes,
        )
    )
    await session.commit()
    await session.refresh(model)

    out = ModelOut.model_validate(model)
    out.provider_slug = provider.slug
    return out
