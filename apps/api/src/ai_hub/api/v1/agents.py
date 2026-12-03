"""Agentes: catálogo, versões e invocação.

Segue a anatomia definida pelo dono do produto: caminho de URL próprio,
componentes compartilhados do Hub, memória própria e models.

Versões são imutáveis (ADR-0005): editar cria uma nova, e publicar move o
ponteiro. É o que permite reproduzir um run antigo e avaliar por versão.
"""

import json
from collections.abc import AsyncIterator, Sequence
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import NamedTuple
from uuid import UUID

from fastapi import APIRouter, Query, Request, status
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from ai_hub.api import errors
from ai_hub.api.deps import CurrentPrincipal, Db
from ai_hub.api.v1.schemas import (
    AgentCreate,
    AgentInsights,
    AgentOut,
    AgentTimeline,
    AgentUpdate,
    AgentVersionIn,
    AgentVersionOut,
    InsightOut,
    InvokeRequest,
    InvokeResponse,
    Page,
    PublishRequest,
    SimilarAgent,
    TimelineEntry,
    VersionDiffOut,
)
from ai_hub.db.models import Agent, AgentVersion, AuditLog, Model, Run, Team
from ai_hub.db.session import get_sessionmaker
from ai_hub.domain.changelog import (
    Snapshot,
    build_idf,
    coverage,
    diff,
    matched_terms,
    summarize,
)
from ai_hub.domain.insights import analyze
from ai_hub.logging import get_logger
from ai_hub.pipeline.materialize import capabilities_of, snapshot_of
from ai_hub.providers.base import Message
from ai_hub.runtime.agent import AgentRunner, load_version
from ai_hub.runtime.events import RunEvent, RunFailed, RunFinished
from ai_hub.runtime.tools import NATIVE_TOOLS
from ai_hub.runtime.tracing import RunRecorder

router = APIRouter(prefix="/agents", tags=["agentes"])

LIMIAR_PARECIDO = 0.12
"""Fração ponderada do pedido que o agente já cobre para ele valer um aviso.

**O limiar sozinho não é confiável, e isso é por desenho.** Medido no
catálogo real, com peso por raridade:

| pedido                                   | agente        | grau  |
|------------------------------------------|---------------|-------|
| consultoria COBOL → o próprio consultor   | relevante     | 0.642 |
| consultoria COBOL → o gerador de COBOL    | relevante     | 0.194 |
| notas fiscais → um planejador de viagens  | coincidência  | 0.240 |
| políticas de RH → qualquer um             | irrelevante   | 0.025 |

Repare na terceira linha: ela fica **acima** da segunda. "valor total"
aparece tanto num pedido de nota fiscal quanto num agente de viagem, e com
seis documentos o IDF não tem amostra para saber que "valor" é genérico e
"cobol" não. Nenhum limiar separa esses dois casos com saco de palavras
nesta escala.

A saída não foi calibrar mais, foi parar de depender do número: a resposta
traz `matched_terms`, e ver "cobol, mainframe" ao lado de um agente é
diferente de ver "valor, total" num piscar de olhos. O limiar baixo serve só
para cortar o lixo evidente; quem decide é quem lê.

Quando houver busca semântica (o Weaviate já está no compose), esta função
vira uma chamada de embedding e o problema desaparece — é a evolução
natural, não uma reescrita."""
log = get_logger(__name__)


# ─── Serialização ───────────────────────────────────────────────────────────


JANELA = timedelta(days=7)


class _Uso(NamedTuple):
    """Uso de um agente nos últimos 7 dias, para o card do catálogo."""

    runs: int
    cost: Decimal | None
    errors: int
    last_run_at: datetime | None
    last_run_status: str | None = None
    runs_prev: int = 0
    cost_prev: Decimal | None = None
    runs_series: tuple[int, ...] = ()
    errors_series: tuple[int, ...] = ()


async def _uso_recente(session: Db, agent_ids: Sequence[UUID]) -> dict[UUID, _Uso]:
    """Agrega runs por agente em **uma** consulta.

    Uma consulta por card transformaria um catálogo de 50 agentes em 50
    idas ao banco só para desenhar a lista.

    O custo soma apenas o que tem preço conhecido, e `cost` volta nulo quando
    nenhum run teve custo apurado — zero diria que rodou de graça, que é
    diferente de não saber (mesma regra de `Model.price_in_per_mtok`).
    """
    if not agent_ids:
        return {}
    agora = datetime.now(UTC)
    desde = agora - JANELA
    linhas = (
        await session.execute(
            select(
                Run.subject_id,
                func.count().label("runs"),
                func.sum(Run.cost_usd).label("custo"),
                func.count(Run.cost_usd).label("com_custo"),
                func.count().filter(Run.status == "failed").label("erros"),
                func.max(Run.queued_at).label("ultimo"),
            )
            .where(
                Run.subject_kind == "agent",
                Run.subject_id.in_(agent_ids),
                Run.queued_at >= desde,
            )
            .group_by(Run.subject_id)
        )
    ).all()
    # Janela anterior, para a variação. Consulta separada em vez de um
    # `filter` por janela na mesma: o índice de `queued_at` serve as duas, e
    # duas consultas simples leem melhor que uma com seis agregados
    # condicionais.
    anterior = {
        linha.subject_id: linha
        for linha in (
            await session.execute(
                select(
                    Run.subject_id,
                    func.count().label("runs"),
                    func.sum(Run.cost_usd).label("custo"),
                    func.count(Run.cost_usd).label("com_custo"),
                )
                .where(
                    Run.subject_kind == "agent",
                    Run.subject_id.in_(agent_ids),
                    Run.queued_at >= desde - JANELA,
                    Run.queued_at < desde,
                )
                .group_by(Run.subject_id)
            )
        ).all()
    }

    # Série diária para a sparkline.
    dia = func.date_trunc("day", Run.queued_at).label("dia")
    por_dia: dict[UUID, dict[date, tuple[int, int]]] = {}
    for linha in (
        await session.execute(
            select(
                Run.subject_id,
                dia,
                func.count().label("runs"),
                func.count().filter(Run.status == "failed").label("erros"),
            )
            .where(
                Run.subject_kind == "agent",
                Run.subject_id.in_(agent_ids),
                Run.queued_at >= desde,
            )
            .group_by(Run.subject_id, dia)
        )
    ).all():
        por_dia.setdefault(linha.subject_id, {})[linha.dia.date()] = (
            int(linha.runs),
            int(linha.erros),
        )

    # Status da última execução de cada agente.
    ultimo_status: dict[UUID, str] = {}
    for linha in (
        await session.execute(
            select(Run.subject_id, Run.status, Run.queued_at)
            .where(
                Run.subject_kind == "agent",
                Run.subject_id.in_(agent_ids),
                Run.queued_at >= desde,
            )
            .order_by(Run.subject_id, Run.queued_at.desc())
            .distinct(Run.subject_id)
        )
    ).all():
        ultimo_status[linha.subject_id] = linha.status

    hoje = agora.date()
    dias = [hoje - timedelta(days=n) for n in range(6, -1, -1)]

    resultado: dict[UUID, _Uso] = {}
    for linha in linhas:
        serie = por_dia.get(linha.subject_id, {})
        ant = anterior.get(linha.subject_id)
        resultado[linha.subject_id] = _Uso(
            runs=int(linha.runs),
            cost=linha.custo if linha.com_custo else None,
            errors=int(linha.erros),
            last_run_at=linha.ultimo,
            last_run_status=ultimo_status.get(linha.subject_id),
            runs_prev=int(ant.runs) if ant else 0,
            cost_prev=(ant.custo if ant and ant.com_custo else None),
            runs_series=tuple(serie.get(d, (0, 0))[0] for d in dias),
            errors_series=tuple(serie.get(d, (0, 0))[1] for d in dias),
        )
    return resultado


async def _to_out(session: Db, agent: Agent, uso: _Uso | None = None) -> AgentOut:
    out = AgentOut.model_validate(agent)
    if uso is not None:
        out.runs_7d = uso.runs
        out.cost_7d = uso.cost
        out.errors_7d = uso.errors
        out.last_run_at = uso.last_run_at
        out.last_run_status = uso.last_run_status
        out.runs_prev_7d = uso.runs_prev
        out.cost_prev_7d = uso.cost_prev
        out.runs_series = list(uso.runs_series)
        out.errors_series = list(uso.errors_series)
    for attr, version_id in (
        ("current_version", agent.current_version_id),
        ("draft_version", agent.draft_version_id),
    ):
        if version_id:
            versao = await session.get(AgentVersion, version_id)
            if versao:
                setattr(out, attr, versao.version)
                if attr == "current_version" or out.model_ref is None:
                    modelo = await session.get(Model, versao.model_id)
                    out.model_ref = modelo.model_ref if modelo else None
                    out.tool_count = len(versao.tool_bindings)
    if agent.owner_team_id:
        time_ = await session.get(Team, agent.owner_team_id)
        out.owner_team_slug = time_.slug if time_ else None
    return out


async def _load(
    session: Db, principal: CurrentPrincipal, id_or_slug: str, *, archived: bool = False
) -> Agent:
    """Carrega o agente. `archived` inclui os arquivados.

    O padrão exclui arquivado porque ele não deve aparecer onde se opera. Mas
    quem arquiva precisa poder restaurar ou apagar de vez, e sem esta saída o
    arquivamento vira armadilha: o agente some do catálogo e nenhum endpoint
    o alcança mais.
    """
    stmt = select(Agent).where(Agent.workspace_id == principal.workspace_id)
    if not archived:
        stmt = stmt.where(Agent.archived_at.is_(None))
    try:
        stmt = stmt.where(Agent.id == UUID(id_or_slug))
    except ValueError:
        stmt = stmt.where(Agent.slug == id_or_slug)
    agent = (await session.execute(stmt)).scalar_one_or_none()
    if agent is None:
        raise errors.not_found("Agente", id_or_slug)
    return agent


async def _validate_models(
    session: Db, principal: CurrentPrincipal, payload: AgentVersionIn
) -> Model:
    """O modelo primário é obrigatório e precisa estar habilitado (ADR-0012).

    Os fallbacks são validados por **capacidade**: um fallback que não suporta
    chamada de ferramenta transforma degradação em falha, que é pior do que
    não ter fallback nenhum.
    """
    primario = await session.get(Model, payload.model_id)
    if primario is None:
        raise errors.not_found("Modelo", str(payload.model_id))
    if not primario.enabled:
        raise errors.conflict(
            f"O modelo '{primario.model_ref}' não está habilitado. "
            "Habilite-o em Configurações → Provedores."
        )

    exige_tools = bool(payload.tool_bindings)
    if exige_tools and not primario.supports_tools:
        raise errors.conflict(
            f"O modelo '{primario.model_ref}' não suporta chamada de ferramenta, "
            "mas o agente tem ferramentas vinculadas."
        )

    for fallback_id in payload.fallback_model_ids:
        if fallback_id == payload.model_id:
            raise errors.conflict("Um fallback não pode ser igual ao modelo primário.")
        fallback = await session.get(Model, fallback_id)
        if fallback is None:
            raise errors.not_found("Modelo de fallback", str(fallback_id))
        if not fallback.enabled:
            raise errors.conflict(f"O fallback '{fallback.model_ref}' não está habilitado.")
        if exige_tools and not fallback.supports_tools:
            raise errors.conflict(
                f"O fallback '{fallback.model_ref}' não suporta chamada de "
                "ferramenta, exigida por este agente. Um fallback incompatível "
                "transforma degradação em falha."
            )

    desconhecidas = [b.tool for b in payload.tool_bindings if b.tool not in NATIVE_TOOLS]
    if desconhecidas:
        raise errors.conflict(
            f"Ferramentas desconhecidas: {', '.join(desconhecidas)}. "
            f"Disponíveis nesta fase: {', '.join(sorted(NATIVE_TOOLS))}."
        )
    return primario


def _new_version(
    agent_id: UUID, numero: int, payload: AgentVersionIn, autor: UUID | None
) -> AgentVersion:
    return AgentVersion(
        agent_id=agent_id,
        version=numero,
        system_prompt=payload.system_prompt,
        model_id=payload.model_id,
        fallback_model_ids=payload.fallback_model_ids,
        params=payload.params.model_dump(),
        limits=payload.limits.model_dump(),
        tool_bindings=[b.model_dump(mode="json") for b in payload.tool_bindings],
        memory_bindings=[b.model_dump(mode="json") for b in payload.memory_bindings],
        output_schema=payload.output_schema,
        changelog=payload.changelog,
        created_by=autor,
    )


# ─── Catálogo ───────────────────────────────────────────────────────────────


@router.get("", response_model=Page[AgentOut], summary="Listar agentes")
async def list_agents(
    session: Db,
    principal: CurrentPrincipal,
    q: str | None = Query(default=None),
    lifecycle: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
) -> Page[AgentOut]:
    filtros = [Agent.workspace_id == principal.workspace_id, Agent.archived_at.is_(None)]
    if lifecycle:
        filtros.append(Agent.lifecycle == lifecycle)
    if q:
        padrao = f"%{q.lower()}%"
        filtros.append(
            func.lower(Agent.name).like(padrao)
            | Agent.slug.like(padrao)
            | func.lower(Agent.description).like(padrao)
        )

    agentes = list(
        (
            await session.execute(select(Agent).where(*filtros).order_by(Agent.name).limit(limit))
        ).scalars()
    )
    total = (
        await session.execute(select(func.count()).select_from(Agent).where(*filtros))
    ).scalar_one()
    uso = await _uso_recente(session, [a.id for a in agentes])
    return Page[AgentOut](
        data=[await _to_out(session, a, uso.get(a.id)) for a in agentes], total=int(total)
    )


@router.get(
    "/similar",
    response_model=list[SimilarAgent],
    summary="Agentes parecidos com um pedido",
)
async def similar(
    session: Db,
    principal: CurrentPrincipal,
    description: str = Query(min_length=10, max_length=4000),
    limit: int = Query(default=3, ge=1, le=10),
) -> list[SimilarAgent]:
    """Antes de criar o segundo agente do mesmo domínio, mostra o primeiro.

    Existe por um caso concreto: um agente gerador de COBOL e, depois, um
    agente consultor de COBOL. São dois agentes legítimos — têm contratos de
    saída diferentes, código num, parecer no outro — mas o conhecimento de
    domínio ficou duplicado em dois prompts que agora divergem sozinhos.

    O endpoint **não decide**. Ele mostra o que já existe e deixa a escolha
    com quem pede: evoluir o agente existente, ou criar outro sabendo que a
    sobreposição é essa. Decidir por conta própria fundiria agentes que
    deveriam ser separados.

    A medida é sobreposição de palavras significativas entre a descrição
    pedida e a descrição somada às capacidades do agente. É grosseira de
    propósito: serve para chamar atenção, não para concluir.
    """
    agentes = list(
        (
            await session.execute(
                select(Agent).where(
                    Agent.workspace_id == principal.workspace_id,
                    Agent.archived_at.is_(None),
                )
            )
        ).scalars()
    )

    # Monta o texto de cada agente primeiro: o peso das palavras depende do
    # catálogo inteiro, não de um agente por vez.
    perfis: list[tuple[Agent, AgentVersion | None, tuple[str, ...], str]] = []
    for agente in agentes:
        version_id = agente.current_version_id or agente.draft_version_id
        versao = await session.get(AgentVersion, version_id) if version_id else None
        capacidades = capabilities_of(versao.blueprint) if versao else ()
        perfis.append(
            (agente, versao, capacidades, " ".join([agente.name, agente.description, *capacidades]))
        )

    idf = build_idf([texto for _, _, _, texto in perfis])

    achados: list[SimilarAgent] = []
    for agente, versao, capacidades, texto in perfis:
        grau = coverage(description, texto, idf)
        if grau < LIMIAR_PARECIDO:
            continue
        modelo = await session.get(Model, versao.model_id) if versao else None
        achados.append(
            SimilarAgent(
                id=agente.id,
                slug=agente.slug,
                name=agente.name,
                description=agente.description,
                lifecycle=agente.lifecycle,
                similarity=round(grau, 3),
                matched_terms=matched_terms(description, texto, idf),
                capabilities=list(capacidades),
                model_ref=modelo.model_ref if modelo else None,
            )
        )

    achados.sort(key=lambda a: a.similarity, reverse=True)
    return achados[:limit]


@router.post(
    "", response_model=AgentOut, status_code=status.HTTP_201_CREATED, summary="Criar agente"
)
async def create_agent(payload: AgentCreate, session: Db, principal: CurrentPrincipal) -> AgentOut:
    principal.require_role("platform", "builder")
    await _validate_models(session, principal, payload.version)

    agent = Agent(
        workspace_id=principal.workspace_id,
        slug=payload.slug,
        url_path=payload.url_path or payload.slug,
        name=payload.name,
        description=payload.description,
        owner_team_id=payload.owner_team_id,
        tags=payload.tags,
        visibility=payload.visibility,
        lifecycle="draft",
        created_by=principal.user_id,
    )
    session.add(agent)
    try:
        await session.flush()
    except IntegrityError as exc:
        await session.rollback()
        raise errors.conflict(
            f"Já existe um agente com o identificador '{payload.slug}' ou o "
            f"caminho '{payload.url_path or payload.slug}'."
        ) from exc

    versao = _new_version(agent.id, 1, payload.version, principal.user_id)
    session.add(versao)
    await session.flush()
    agent.draft_version_id = versao.id

    session.add(
        AuditLog(
            workspace_id=principal.workspace_id,
            actor_kind=principal.kind,
            actor_id=principal.user_id,
            action="agent.create",
            resource_kind="agent",
            resource_id=agent.id,
            after={"slug": agent.slug, "url_path": agent.url_path},
        )
    )
    await session.commit()
    await session.refresh(agent)
    return await _to_out(session, agent)


@router.get("/{id_or_slug}", response_model=AgentOut, summary="Detalhar agente")
async def get_agent(id_or_slug: str, session: Db, principal: CurrentPrincipal) -> AgentOut:
    return await _to_out(session, await _load(session, principal, id_or_slug))


@router.patch("/{id_or_slug}", response_model=AgentOut, summary="Atualizar metadados")
async def update_agent(
    id_or_slug: str, payload: AgentUpdate, session: Db, principal: CurrentPrincipal
) -> AgentOut:
    principal.require_role("platform", "builder")
    agent = await _load(session, principal, id_or_slug)
    mudancas = payload.model_dump(exclude_unset=True)
    for campo, valor in mudancas.items():
        setattr(agent, campo, valor)
    session.add(
        AuditLog(
            workspace_id=principal.workspace_id,
            actor_kind=principal.kind,
            actor_id=principal.user_id,
            action="agent.update",
            resource_kind="agent",
            resource_id=agent.id,
            after={k: (str(v) if isinstance(v, UUID) else v) for k, v in mudancas.items()},
        )
    )
    await session.commit()
    await session.refresh(agent)
    return await _to_out(session, agent)


# ─── Versões ────────────────────────────────────────────────────────────────


@router.post(
    "/{id_or_slug}/restore",
    response_model=AgentOut,
    summary="Restaurar agente arquivado",
)
async def restore_agent(id_or_slug: str, session: Db, principal: CurrentPrincipal) -> AgentOut:
    """Desfaz o arquivamento.

    O agente volta como rascunho, nunca como publicado: ele saiu do ar, e
    repor no ar é decisão explícita de quem publica — não efeito colateral de
    desfazer uma remoção.
    """
    principal.require_role("platform", "builder")
    agent = await _load(session, principal, id_or_slug, archived=True)
    if agent.archived_at is None:
        raise errors.conflict(f"'{agent.slug}' não está arquivado.")

    agent.archived_at = None
    agent.lifecycle = "draft"
    session.add(
        AuditLog(
            workspace_id=principal.workspace_id,
            actor_kind=principal.kind,
            actor_id=principal.user_id,
            action="agent.restore",
            resource_kind="agent",
            resource_id=agent.id,
            after={"slug": agent.slug, "lifecycle": "draft"},
        )
    )
    await session.commit()
    await session.refresh(agent)
    return await _to_out(session, agent)


@router.delete(
    "/{id_or_slug}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Remover agente",
)
async def delete_agent(
    id_or_slug: str,
    session: Db,
    principal: CurrentPrincipal,
    purge: bool = Query(
        default=False,
        description="Apaga de vez, incluindo versões, conversas e memórias.",
    ),
) -> None:
    """Arquiva o agente — ou apaga, com `purge`.

    Arquivar é o padrão por uma razão específica: o caminho `/a/{url_path}` é
    contrato publicado. Apagar libera o caminho para outro agente ocupar, e
    quem integrou passa a falar com um agente diferente sem perceber. O
    arquivamento mantém o caminho reservado.

    `purge` existe porque limpar um workspace de testes não deveria exigir
    SQL — foi o que precisei fazer antes de este endpoint existir. Ele apaga
    versões, conversas e memórias em cascata, e desliga os runs do agente sem
    apagá-los: o histórico de custo é de quem pagou, não do agente, e sumir
    com ele faria o painel de monitoramento mentir sobre o passado.
    """
    principal.require_role("platform", "builder")
    agent = await _load(session, principal, id_or_slug, archived=True)
    if agent.archived_at is not None and not purge:
        raise errors.conflict(
            f"'{agent.slug}' já está arquivado. Use purge=true para apagar de "
            "vez, ou restaure-o antes."
        )
    slug, url_path = agent.slug, agent.url_path

    if purge:
        principal.require_role("platform")
        # Runs ficam, mas apontando para um agente que não existe mais. Por
        # isso `subject_id` é polimórfico e sem chave estrangeira: o rastro
        # sobrevive ao objeto rastreado.
        apagados = len(
            list(
                (
                    await session.execute(
                        select(AgentVersion.id).where(AgentVersion.agent_id == agent.id)
                    )
                ).scalars()
            )
        )
        # Solta os ponteiros antes de apagar: são colunas sem FK declarada
        # (a versão referencia o agente, e o agente a versão — a circularidade
        # impede cascata nos dois sentidos).
        agent.current_version_id = None
        agent.draft_version_id = None
        await session.flush()
        await session.delete(agent)
    else:
        agent.archived_at = datetime.now(UTC)
        agent.lifecycle = "deprecated"
        apagados = 0

    session.add(
        AuditLog(
            workspace_id=principal.workspace_id,
            actor_kind=principal.kind,
            actor_id=principal.user_id,
            action="agent.purge" if purge else "agent.archive",
            resource_kind="agent",
            resource_id=agent.id if not purge else None,
            before={"slug": slug, "url_path": url_path},
            after={"purged": purge, "versoes_apagadas": apagados},
        )
    )
    await session.commit()
    log.info("agente removido", agente=slug, purge=purge)


@router.get(
    "/{id_or_slug}/insights",
    response_model=AgentInsights,
    summary="O que a operação revela sobre o agente",
)
async def insights(
    id_or_slug: str,
    session: Db,
    principal: CurrentPrincipal,
    days: int = Query(default=7, ge=1, le=90),
) -> AgentInsights:
    """Achados sobre como o agente vem se comportando, com evidência.

    Fecha o ciclo entre monitoramento e evolução: os dados para notar que um
    agente precisa de ajuste já estavam em `runs` e `spans`, e ninguém os
    lia. Cada achado traz um texto pronto para o pipeline de evolução — mas
    quem manda evoluir é uma pessoa, que pode ler a evidência e discordar.
    """
    agent = await _load(session, principal, id_or_slug)
    achados = await analyze(session, agent.id, days=days)
    total = (
        await session.execute(
            select(func.count())
            .select_from(Run)
            .where(
                Run.subject_kind == "agent",
                Run.subject_id == agent.id,
                Run.queued_at >= datetime.now(UTC) - timedelta(days=days),
            )
        )
    ).scalar_one()
    return AgentInsights(
        agent_slug=agent.slug,
        days=days,
        runs=int(total),
        insights=[
            InsightOut(
                kind=a.kind,
                severity=a.severity,
                title=a.title,
                detail=a.detail,
                evidence=a.evidence,
                suggestion=a.suggestion,
                affected_runs=a.affected_runs,
            )
            for a in achados
        ],
    )


@router.get(
    "/{id_or_slug}/timeline",
    response_model=AgentTimeline,
    summary="Linha do tempo do agente",
)
async def timeline(id_or_slug: str, session: Db, principal: CurrentPrincipal) -> AgentTimeline:
    """Como o agente chegou até aqui: o que cada versão ganhou, e se rodou.

    O resumo é **recalculado** a partir do diff entre versões, em vez de lido
    da coluna `changelog`. Duas razões: as versões criadas antes do diff
    existir têm changelog genérico gravado, e um resumo derivado da
    configuração não pode divergir dela.
    """
    agent = await _load(session, principal, id_or_slug)
    versoes = list(
        (
            await session.execute(
                select(AgentVersion)
                .where(AgentVersion.agent_id == agent.id)
                .order_by(AgentVersion.version)
            )
        ).scalars()
    )

    uso = {
        linha.subject_version: linha
        for linha in (
            await session.execute(
                select(
                    Run.subject_version,
                    func.count().label("runs"),
                    func.sum(Run.cost_usd).label("custo"),
                    func.count(Run.cost_usd).label("com_custo"),
                    func.count().filter(Run.status == "failed").label("erros"),
                )
                .where(Run.subject_kind == "agent", Run.subject_id == agent.id)
                .group_by(Run.subject_version)
            )
        ).all()
    }

    entradas: list[TimelineEntry] = []
    anterior: Snapshot | None = None
    for versao in versoes:
        atual = await snapshot_of(session, versao)
        mudanca = diff(anterior, atual)
        estat = uso.get(versao.version)
        entradas.append(
            TimelineEntry(
                version=versao.version,
                created_at=versao.created_at,
                published_at=versao.published_at,
                is_current=versao.id == agent.current_version_id,
                changelog=versao.changelog or "",
                summary=summarize(mudanca, first=anterior is None),
                origin="pipeline" if versao.pipeline_id else "manual",
                capabilities=list(atual.capabilities),
                diff=VersionDiffOut(
                    capabilities_added=list(mudanca.capabilities_added),
                    capabilities_removed=list(mudanca.capabilities_removed),
                    capabilities_reworded=list(mudanca.capabilities_reworded),
                    tools_added=list(mudanca.tools_added),
                    tools_removed=list(mudanca.tools_removed),
                    model_from=mudanca.model_from,
                    model_to=mudanca.model_to,
                    fallbacks_changed=mudanca.fallbacks_changed,
                    limits_changed=list(mudanca.limits_changed),
                    params_changed=list(mudanca.params_changed),
                    prompt_delta_chars=mudanca.prompt_delta_chars,
                    prompt_changed=mudanca.prompt_changed,
                ),
                model_ref=atual.model_ref or None,
                tool_count=len(atual.tools),
                runs=int(estat.runs) if estat else 0,
                cost_usd=(estat.custo if estat and estat.com_custo else None),
                errors=int(estat.erros) if estat else 0,
            )
        )
        anterior = atual

    entradas.reverse()
    return AgentTimeline(agent_slug=agent.slug, agent_name=agent.name, entries=entradas)


@router.get(
    "/{id_or_slug}/versions", response_model=Page[AgentVersionOut], summary="Listar versões"
)
async def list_versions(
    id_or_slug: str, session: Db, principal: CurrentPrincipal
) -> Page[AgentVersionOut]:
    agent = await _load(session, principal, id_or_slug)
    versoes = list(
        (
            await session.execute(
                select(AgentVersion)
                .where(AgentVersion.agent_id == agent.id)
                .order_by(AgentVersion.version.desc())
            )
        ).scalars()
    )
    saida = []
    for v in versoes:
        out = AgentVersionOut.model_validate(v)
        modelo = await session.get(Model, v.model_id)
        out.model_ref = modelo.model_ref if modelo else None
        saida.append(out)
    return Page[AgentVersionOut](data=saida, total=len(saida))


@router.post(
    "/{id_or_slug}/versions",
    response_model=AgentVersionOut,
    status_code=status.HTTP_201_CREATED,
    summary="Criar nova versão",
)
async def create_version(
    id_or_slug: str, payload: AgentVersionIn, session: Db, principal: CurrentPrincipal
) -> AgentVersionOut:
    principal.require_role("platform", "builder")
    agent = await _load(session, principal, id_or_slug)
    modelo = await _validate_models(session, principal, payload)

    ultima = (
        await session.execute(
            select(func.max(AgentVersion.version)).where(AgentVersion.agent_id == agent.id)
        )
    ).scalar_one() or 0

    versao = _new_version(agent.id, ultima + 1, payload, principal.user_id)
    session.add(versao)
    await session.flush()
    agent.draft_version_id = versao.id

    session.add(
        AuditLog(
            workspace_id=principal.workspace_id,
            actor_kind=principal.kind,
            actor_id=principal.user_id,
            action="agent.version.create",
            resource_kind="agent",
            resource_id=agent.id,
            after={"version": versao.version},
        )
    )
    await session.commit()
    await session.refresh(versao)

    out = AgentVersionOut.model_validate(versao)
    out.model_ref = modelo.model_ref
    return out


@router.post("/{id_or_slug}/publish", response_model=AgentOut, summary="Publicar versão")
async def publish(
    id_or_slug: str, payload: PublishRequest, session: Db, principal: CurrentPrincipal
) -> AgentOut:
    """Publicar é ato explícito, e exige ter sido testada ao menos uma vez.

    Agente publicado que nunca executou é a origem mais comum de incidente
    bobo, e o custo da exigência é um clique (ADR-0012).
    """
    principal.require_role("platform", "builder")
    agent = await _load(session, principal, id_or_slug)

    versao = await load_version(session, agent, version=payload.version)
    if versao is None:
        raise errors.not_found("Versão", str(payload.version or "rascunho"))
    if versao.id == agent.current_version_id:
        raise errors.conflict(f"A versão {versao.version} já está publicada.")
    if versao.tested_at is None:
        raise errors.conflict(
            f"A versão {versao.version} nunca foi executada. Teste-a no "
            "playground antes de publicar."
        )

    agent.current_version_id = versao.id
    agent.lifecycle = "published"
    versao.published_at = datetime.now(UTC)
    if agent.draft_version_id == versao.id:
        agent.draft_version_id = None

    session.add(
        AuditLog(
            workspace_id=principal.workspace_id,
            actor_kind=principal.kind,
            actor_id=principal.user_id,
            action="agent.publish",
            resource_kind="agent",
            resource_id=agent.id,
            after={"version": versao.version},
        )
    )
    await session.commit()
    await session.refresh(agent)
    log.info("agente publicado", agente=agent.slug, versao=versao.version)
    return await _to_out(session, agent)


# ─── Invocação ──────────────────────────────────────────────────────────────


async def _event_stream(
    agent_id: UUID,
    version_number: int | None,
    mensagem: str,
    workspace_id: UUID,
    actor_user_id: UUID | None,
    trigger: str,
) -> AsyncIterator[str]:
    """Gera SSE.

    Sessão própria, desacoplada da do request: o stream vive mais que o
    handler, e a sessão do request já terá sido fechada quando os últimos
    eventos saírem.
    """
    async with get_sessionmaker()() as session:
        agent = await session.get(Agent, agent_id)
        if agent is None:
            yield _sse({"type": "run_failed", "kind": "not_found", "message": "agente removido"})
            return
        versao = await load_version(session, agent, version=version_number)
        if versao is None:
            yield _sse({"type": "run_failed", "kind": "no_version", "message": "sem versão"})
            return

        recorder = await RunRecorder.start(
            session,
            workspace_id=workspace_id,
            kind="agent",
            subject_kind="agent",
            subject_id=agent.id,
            subject_version=versao.version,
            trigger_source=trigger,
            payload={"message": mensagem},
            actor_user_id=actor_user_id,
        )
        await session.commit()

        runner = AgentRunner(session, agent=agent, version=versao, recorder=recorder)
        try:
            async for evento in runner.stream([Message.user(mensagem)]):
                yield _sse(evento.model_dump(mode="json"))
                if isinstance(evento, RunFinished) and versao.tested_at is None:
                    versao.tested_at = datetime.now(UTC)
            await session.commit()
        except Exception as exc:
            log.exception("falha no stream", agente=agent.slug)
            await session.rollback()
            yield _sse({"type": "run_failed", "kind": "internal", "message": str(exc)[:300]})


def _sse(payload: dict[str, object]) -> str:
    tipo = payload.get("type", "message")
    return f"event: {tipo}\ndata: {json.dumps(payload, ensure_ascii=False, default=str)}\n\n"


@router.post(
    "/{id_or_slug}/invoke",
    # A resposta é SSE ou JSON conforme `stream`, e o FastAPI não deriva
    # schema de união com Response. O contrato JSON é InvokeResponse.
    response_model=None,
    responses={200: {"model": InvokeResponse}},
    summary="Executar o agente",
)
async def invoke(
    id_or_slug: str,
    payload: InvokeRequest,
    request: Request,
    session: Db,
    principal: CurrentPrincipal,
) -> StreamingResponse | InvokeResponse:
    agent = await _load(session, principal, id_or_slug)
    versao = await load_version(session, agent, version=payload.version)
    if versao is None:
        raise errors.conflict(
            "Este agente não tem versão executável. Crie uma configuração primeiro."
        )

    trigger = "playground" if payload.version is not None else "api"

    if payload.stream:
        return StreamingResponse(
            _event_stream(
                agent.id,
                payload.version,
                payload.message,
                principal.workspace_id,
                principal.user_id,
                trigger,
            ),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    recorder = await RunRecorder.start(
        session,
        workspace_id=principal.workspace_id,
        kind="agent",
        subject_kind="agent",
        subject_id=agent.id,
        subject_version=versao.version,
        trigger_source=trigger,
        payload={"message": payload.message},
        actor_user_id=principal.user_id,
    )
    runner = AgentRunner(session, agent=agent, version=versao, recorder=recorder)

    final: RunEvent | None = None
    async for evento in runner.stream([Message.user(payload.message)]):
        if isinstance(evento, RunFinished | RunFailed):
            final = evento

    if versao.tested_at is None and isinstance(final, RunFinished):
        versao.tested_at = datetime.now(UTC)
    await session.commit()

    run = recorder.run
    if isinstance(final, RunFailed):
        raise errors.ProblemError(
            type_=f"run-{final.kind}",
            title="A execução falhou",
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=final.message,
            extra={"run_id": str(run.id), "partial_text": final.partial_text},
        )

    return InvokeResponse(
        run_id=run.id,
        status=run.status,
        text=str(texto) if (texto := (run.output or {}).get("text")) else None,
        tokens_in=run.tokens_in,
        tokens_out=run.tokens_out,
        cost_usd=float(run.cost_usd) if run.cost_usd is not None else None,
        iterations=run.iterations,
        duration_ms=run.duration_ms or 0,
        used_fallback=run.used_fallback,
    )
