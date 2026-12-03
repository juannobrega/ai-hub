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
    ChainOut,
    ChainStep,
    FallbackChainUpdate,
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
from ai_hub.db.models import Agent, AgentVersion, AuditLog, Credential, Model, Provider
from ai_hub.logging import get_logger
from ai_hub.providers.catalog import (
    OPENAI_BASE_URL,
    ModelSpec,
    fetch_anthropic_models,
    fetch_openai_models,
    fetch_openrouter_models,
    models_for_provider_kind,
)
from ai_hub.providers.errors import ProviderError
from ai_hub.providers.execution import resolve_chain
from ai_hub.providers.registry import registry
from ai_hub.security.crypto import seal
from ai_hub.security.secrets import resolve_credential, resolver

router = APIRouter(tags=["provedores"])
log = get_logger(__name__)

_CAPABILITIES = {
    "anthropic": {"chat": True, "tools": True, "vision": True, "prompt_cache": True},
    "openrouter": {"chat": True, "tools": True, "vision": True, "prompt_cache": False},
    "openai": {"chat": True, "tools": True, "vision": True, "prompt_cache": True},
    "openai_compatible": {"chat": True, "tools": True, "vision": False},
}

# A interface oferece quatro opções — "custom" é o nome de produto para
# qualquer endpoint compatível com OpenAI que não seja a própria OpenAI. O
# banco guarda o termo técnico, e os dois são separados porque o que muda
# entre eles importa: a OpenAI tem endereço padrão, catálogo autenticado e
# cabeçalhos de organização e projeto; um gateway interno não tem nada disso.
_KIND_TO_DB = {
    "anthropic": "anthropic",
    "openrouter": "openrouter",
    "openai": "openai",
    "custom": "openai_compatible",
}
_KIND_TO_API = {v: k for k, v in _KIND_TO_DB.items()}


# ─── Serialização ───────────────────────────────────────────────────────────


async def _to_out(session: Db, provider: Provider) -> ProviderOut:
    totals = (
        await session.execute(
            select(
                func.count(),
                func.count().filter(Model.enabled.is_(True)),
                func.count().filter(Model.fallback_order.isnot(None)),
            ).where(Model.provider_id == provider.id)
        )
    ).one()
    out = ProviderOut.model_validate(provider)
    out.kind = _KIND_TO_API.get(provider.kind, provider.kind)
    out.model_count = int(totals[0])
    out.enabled_model_count = int(totals[1])
    out.chain_length = int(totals[2])
    if provider.credential is not None:
        out.credential_slug = provider.credential.slug
        out.credential_hint = provider.credential.hint
        out.credential_backend = provider.credential.backend
    return out


async def _credential_from_key(
    session: Db, workspace_id: UUID, slug: str, name: str, api_key: str
) -> Credential:
    """Cria (ou rotaciona) a credencial própria do provedor.

    Configurar um provedor não deve exigir passar antes pela tela de
    credenciais: a chave digitada aqui vira uma credencial cifrada com nome
    derivado do provedor.
    """
    cred_slug = f"{slug}-key"
    credential = (
        await session.execute(
            select(Credential).where(
                Credential.workspace_id == workspace_id, Credential.slug == cred_slug
            )
        )
    ).scalar_one_or_none()
    sealed = seal(api_key)
    if credential is None:
        credential = Credential(
            workspace_id=workspace_id,
            slug=cred_slug,
            name=f"{name} (chave)",
            kind="api_key",
            backend="db",
        )
        session.add(credential)
    credential.backend = "db"
    credential.ref = None
    credential.secret_ciphertext = sealed.ciphertext
    credential.secret_nonce = sealed.nonce
    credential.key_id = sealed.key_id
    credential.hint = sealed.hint
    await session.flush()
    return credential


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

    kind_db = _KIND_TO_DB[payload.kind]
    credential_id = payload.credential_id
    if payload.api_key:
        credential = await _credential_from_key(
            session,
            principal.workspace_id,
            payload.slug,
            payload.display_name,
            payload.api_key,
        )
        credential_id = credential.id

    provider = Provider(
        workspace_id=principal.workspace_id,
        slug=payload.slug,
        kind=kind_db,
        display_name=payload.display_name,
        base_url=payload.base_url,
        credential_id=credential_id,
        capabilities=_CAPABILITIES.get(kind_db, {}),
        config=payload.config,
        priority=payload.priority,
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


# ─── Cadeia de fallback ─────────────────────────────────────────────────────
#
# ATENÇÃO À ORDEM DESTE ARQUIVO: "/providers/chain" tem caminho literal e
# precisa vir ANTES de "/providers/{id_or_slug}". O FastAPI resolve rotas por
# ordem de declaração — invertido, a parametrizada casa com "chain" e devolve
# 404 de provedor inexistente. Há teste cobrindo isso.


@router.get(
    "/providers/chain",
    response_model=ChainOut,
    summary="Cadeia de fallback resolvida",
)
async def get_chain(session: Db, principal: CurrentPrincipal) -> ChainOut:
    """A ordem real de tentativa, montada de `providers.priority` e
    `models.fallback_order`.

    Cada passo diz se é **usável**: um candidato cuja credencial não resolve
    aparece na lista, mas marcado — assim a tela não promete uma rede de
    segurança que a execução não tem.
    """
    rows = (
        await session.execute(
            select(Model, Provider)
            .join(Provider, Provider.id == Model.provider_id)
            .where(
                Provider.workspace_id == principal.workspace_id,
                Provider.archived_at.is_(None),
                Model.fallback_order.isnot(None),
            )
            .order_by(Provider.priority, Model.fallback_order, Model.model_ref)
        )
    ).all()

    # Resolve a credencial uma vez por provedor, não uma vez por modelo.
    cache: dict[UUID, tuple[bool, str | None]] = {}

    def _usable(provider: Provider) -> tuple[bool, str | None]:
        if provider.id in cache:
            return cache[provider.id]
        state: tuple[bool, str | None]
        if not provider.enabled:
            state = (False, "provedor desabilitado")
        elif provider.credential is None:
            state = (False, "sem credencial configurada")
        else:
            try:
                resolve_credential(provider.credential)
                state = (True, None)
            except Exception as exc:  # noqa: BLE001 - qualquer falha = inutilizável
                state = (False, str(exc)[:160])
        cache[provider.id] = state
        return state

    steps: list[ChainStep] = []
    for position, (model, provider) in enumerate(rows, start=1):
        usable, reason = _usable(provider)
        if usable and not model.enabled:
            usable, reason = False, "modelo desabilitado"
        steps.append(
            ChainStep(
                position=position,
                provider_slug=provider.slug,
                provider_priority=provider.priority,
                model_id=model.id,
                model_ref=model.model_ref,
                display_name=model.display_name,
                fallback_order=model.fallback_order or 0,
                context_window=model.context_window,
                supports_tools=model.supports_tools,
                price_in_per_mtok=(
                    float(model.price_in_per_mtok) if model.price_in_per_mtok else None
                ),
                price_out_per_mtok=(
                    float(model.price_out_per_mtok) if model.price_out_per_mtok else None
                ),
                usable=usable,
                blocked_reason=reason,
            )
        )

    return ChainOut(steps=steps, usable_steps=sum(1 for s in steps if s.usable))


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
    api_key = changes.pop("api_key", None)
    if api_key:
        credential = await _credential_from_key(
            session,
            principal.workspace_id,
            provider.slug,
            provider.display_name,
            str(api_key),
        )
        provider.credential_id = credential.id
        changes["api_key"] = "rotacionada"
        changes["credential_hint"] = credential.hint
        resolver.invalidate()

    for field, value in changes.items():
        if field in ("api_key", "credential_hint"):
            continue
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


@router.delete(
    "/providers/{id_or_slug}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Remover provedor",
)
async def delete_provider(
    id_or_slug: str,
    session: Db,
    principal: CurrentPrincipal,
    force: bool = Query(
        default=False,
        description="Remove mesmo havendo agentes publicados sobre modelos deste provedor.",
    ),
) -> None:
    """Arquiva o provedor e tira os modelos dele da cadeia de chamada.

    Arquivar, e não apagar: `runs` e `spans` antigos referenciam esses
    modelos, e um histórico de custo que perde a referência do modelo deixa
    de responder "quanto gastamos com quem" — que é metade do motivo de
    existir monitoramento.

    Os modelos saem da ordem de chamada porque cadeia apontando para provedor
    arquivado é promessa que a execução não cumpre.

    Recusa por padrão quando há agente publicado usando um modelo daqui. O
    agente não quebraria — a cadeia assumiria —, mas trocar o modelo de um
    agente publicado sem avisar é mudar o comportamento dele pelas costas.
    """
    principal.require_role("platform")
    provider = await _load(session, principal, id_or_slug)

    modelos = list(
        (await session.execute(select(Model).where(Model.provider_id == provider.id))).scalars()
    )
    ids = [m.id for m in modelos]

    dependentes: list[str] = []
    if ids:
        dependentes = [
            linha.slug
            for linha in (
                await session.execute(
                    select(Agent.slug)
                    .join(AgentVersion, AgentVersion.id == Agent.current_version_id)
                    .where(
                        Agent.workspace_id == principal.workspace_id,
                        Agent.archived_at.is_(None),
                        AgentVersion.model_id.in_(ids),
                    )
                )
            ).all()
        ]

    if dependentes and not force:
        raise errors.conflict(
            f"{len(dependentes)} agente(s) publicado(s) usam modelos de "
            f"'{provider.slug}' como primário: {', '.join(sorted(dependentes)[:10])}. "
            "Eles passariam a responder pelo fallback. Repita com force=true "
            "para remover assim mesmo."
        )

    for modelo in modelos:
        modelo.fallback_order = None
        modelo.enabled = False

    provider.archived_at = datetime.now(UTC)
    provider.enabled = False
    resolver.invalidate()

    session.add(
        AuditLog(
            workspace_id=principal.workspace_id,
            actor_kind=principal.kind,
            actor_id=principal.user_id,
            action="provider.delete",
            resource_kind="provider",
            resource_id=provider.id,
            before={"slug": provider.slug, "enabled": True},
            after={
                "archived": True,
                "modelos_removidos": len(modelos),
                "agentes_afetados": sorted(dependentes),
                "forcado": force,
            },
        )
    )
    await session.commit()
    log.info(
        "provedor arquivado",
        provedor=provider.slug,
        modelos=len(modelos),
        agentes_afetados=len(dependentes),
    )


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
        case "openai":
            if provider.credential is None:
                return (
                    list(models_for_provider_kind("openai")),
                    "lista de referência (sem credencial) — a OpenAI exige chave "
                    "para listar os modelos da conta",
                )
            try:
                api_key = resolve_credential(provider.credential)
                specs = await fetch_openai_models(
                    base_url=provider.base_url or OPENAI_BASE_URL, api_key=api_key
                )
                return specs, "GET /v1/models da OpenAI, cruzado com a tabela de preços"
            except Exception as exc:  # noqa: BLE001
                log.warning("catálogo da OpenAI indisponível", erro=str(exc)[:200])
                return (
                    list(models_for_provider_kind("openai")),
                    "lista de referência (catálogo indisponível) — sincronize de novo",
                )
        case "anthropic":
            if provider.credential is not None:
                try:
                    api_key = resolve_credential(provider.credential)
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


@router.put(
    "/providers/{id_or_slug}/fallback-chain",
    response_model=Page[ModelOut],
    summary="Definir a cadeia do provedor",
)
async def set_fallback_chain(
    id_or_slug: str,
    payload: FallbackChainUpdate,
    session: Db,
    principal: CurrentPrincipal,
) -> Page[ModelOut]:
    """A ordem da lista é a ordem de tentativa.

    Modelos listados são habilitados e recebem posição 1..N. Os que saem da
    lista perdem a posição, mas continuam habilitados — um agente ainda pode
    escolhê-los a dedo; eles só não entram na sequência automática.
    """
    principal.require_role("platform")
    provider = await _load(session, principal, id_or_slug)

    owned = {
        m.id: m
        for m in (
            await session.execute(select(Model).where(Model.provider_id == provider.id))
        ).scalars()
    }

    desconhecidos = [str(mid) for mid in payload.model_ids if mid not in owned]
    if desconhecidos:
        raise errors.conflict(
            f"Estes modelos não pertencem ao provedor '{provider.slug}': "
            f"{', '.join(desconhecidos)}."
        )
    if len(set(payload.model_ids)) != len(payload.model_ids):
        raise errors.conflict("Um modelo não pode aparecer duas vezes na cadeia.")

    for model in owned.values():
        model.fallback_order = None
    for position, model_id in enumerate(payload.model_ids, start=1):
        model = owned[model_id]
        model.fallback_order = position
        # Estar na cadeia implica estar habilitado: posição em modelo
        # desabilitado seria uma promessa que a execução não cumpre.
        model.enabled = True

    session.add(
        AuditLog(
            workspace_id=principal.workspace_id,
            actor_kind=principal.kind,
            actor_id=principal.user_id,
            action="provider.set_fallback_chain",
            resource_kind="provider",
            resource_id=provider.id,
            after={
                "chain": [owned[mid].model_ref for mid in payload.model_ids],
            },
        )
    )
    await session.commit()

    chain = sorted(
        (m for m in owned.values() if m.fallback_order is not None),
        key=lambda m: m.fallback_order or 0,
    )
    data = []
    for model in chain:
        await session.refresh(model)
        out = ModelOut.model_validate(model)
        out.provider_slug = provider.slug
        data.append(out)
    return Page[ModelOut](data=data, total=len(data))


@router.get(
    "/providers/{id_or_slug}/chain-preview",
    response_model=ChainOut,
    summary="Cadeia a partir deste provedor",
)
async def chain_preview(id_or_slug: str, session: Db, principal: CurrentPrincipal) -> ChainOut:
    """Mostra o que o executor faria — montado pelo mesmo código da execução.

    A tela não pode calcular a ordem por conta própria: duas implementações da
    mesma regra divergem, e aí a UI mentiria sobre o comportamento real.
    """
    await _load(session, principal, id_or_slug)
    candidates = await resolve_chain(session, principal.workspace_id)
    steps = [
        ChainStep(
            position=c.position,
            provider_slug=c.provider_row.slug,
            provider_priority=c.provider_row.priority,
            model_id=c.model.id,
            model_ref=c.model.model_ref,
            display_name=c.model.display_name,
            fallback_order=c.model.fallback_order or 0,
            context_window=c.model.context_window,
            supports_tools=c.model.supports_tools,
            price_in_per_mtok=(
                float(c.model.price_in_per_mtok) if c.model.price_in_per_mtok else None
            ),
            price_out_per_mtok=(
                float(c.model.price_out_per_mtok) if c.model.price_out_per_mtok else None
            ),
            usable=True,
        )
        for c in candidates
    ]
    return ChainOut(steps=steps, usable_steps=len(steps))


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
    # Os MESMOS filtros valem para a página e para o total. Contar sem filtrar
    # faria a tela anunciar "465 modelos" enquanto mostra 12 — e qualquer
    # paginação construída sobre esse número ficaria errada.
    filtros = [
        Provider.workspace_id == principal.workspace_id,
        Provider.archived_at.is_(None),
        Model.modality == modality,
    ]
    if provider:
        filtros.append(Provider.slug == provider)
    if enabled is not None:
        filtros.append(Model.enabled.is_(enabled))
    if q:
        pattern = f"%{q.lower()}%"
        filtros.append(
            func.lower(Model.model_ref).like(pattern) | func.lower(Model.display_name).like(pattern)
        )

    rows = (
        await session.execute(
            select(Model, Provider.slug)
            .join(Provider, Provider.id == Model.provider_id)
            .where(*filtros)
            .order_by(Provider.priority, Model.fallback_order, Model.display_name)
            .limit(limit)
        )
    ).all()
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
            .where(*filtros)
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
