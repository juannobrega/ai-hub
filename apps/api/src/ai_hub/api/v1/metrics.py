"""Monitoramento de chamadas: custo, volume, latência e falha.

Uma regra atravessa o módulo: **custo desconhecido não é zero**.

O custo de um run é nulo quando algum modelo usado não tem preço configurado
(ver nota em `Model.price_in_per_mtok`). Somar isso como zero faria o painel
afirmar que a plataforma gastou menos do que gastou — e o erro cresce em
silêncio justamente quando alguém adiciona um modelo novo e esquece o preço.
Por isso toda resposta traz, ao lado do total, quantos runs ficaram sem custo
apurado; a interface mostra o aviso quando esse número passa de zero.
"""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, Query
from sqlalchemy import Numeric, cast, func, select

from ai_hub.api.deps import CurrentPrincipal, Db
from ai_hub.api.v1.schemas import (
    AgentCost,
    CostPoint,
    MetricsOverview,
    ModelCost,
    Totals,
    TriggerCost,
)
from ai_hub.db.models import Agent, Run, Span

router = APIRouter(prefix="/metrics", tags=["monitoramento"])

JANELAS = {"24h": 1, "7d": 7, "30d": 30, "90d": 90}


def _desde(janela: str) -> tuple[datetime, int]:
    dias = JANELAS.get(janela, 7)
    agora = datetime.now(UTC)
    return agora - timedelta(days=dias), dias


@router.get("/overview", response_model=MetricsOverview, summary="Painel de uso e custo")
async def overview(
    session: Db,
    principal: CurrentPrincipal,
    window: str = Query(default="7d", pattern="^(24h|7d|30d|90d)$"),
    agent_id: UUID | None = Query(default=None),
) -> MetricsOverview:
    desde, dias = _desde(window)
    filtros = [Run.workspace_id == principal.workspace_id, Run.queued_at >= desde]
    if agent_id is not None:
        filtros += [Run.subject_kind == "agent", Run.subject_id == agent_id]

    # ─── Totais ─────────────────────────────────────────────────────────────
    # `count(cost_usd)` ignora nulos, então a diferença para `count(*)` é
    # exatamente o número de runs sem custo apurado.
    linha = (
        await session.execute(
            select(
                func.count().label("runs"),
                func.coalesce(func.sum(Run.cost_usd), 0).label("custo"),
                func.count(Run.cost_usd).label("com_custo"),
                func.coalesce(func.sum(Run.tokens_in), 0).label("tin"),
                func.coalesce(func.sum(Run.tokens_out), 0).label("tout"),
                func.count().filter(Run.status == "failed").label("erros"),
                func.count().filter(Run.used_fallback).label("fallbacks"),
                func.percentile_cont(0.5).within_group(cast(Run.duration_ms, Numeric)).label("p50"),
                func.percentile_cont(0.95)
                .within_group(cast(Run.duration_ms, Numeric))
                .label("p95"),
            ).where(*filtros)
        )
    ).one()

    runs = int(linha.runs)
    totals = Totals(
        runs=runs,
        cost_usd=Decimal(linha.custo) if linha.com_custo else None,
        runs_without_cost=runs - int(linha.com_custo),
        tokens_in=int(linha.tin),
        tokens_out=int(linha.tout),
        errors=int(linha.erros),
        fallback_runs=int(linha.fallbacks),
        p50_ms=int(linha.p50) if linha.p50 is not None else None,
        p95_ms=int(linha.p95) if linha.p95 is not None else None,
    )

    # ─── Série diária ───────────────────────────────────────────────────────
    # Dias sem execução são preenchidos com zero: um gráfico que pula o dia
    # vazio comprime o eixo e inventa uma tendência que não existe.
    dia = func.date_trunc("day", Run.queued_at).label("dia")
    pontos = {
        linha_d.dia.date(): linha_d
        for linha_d in (
            await session.execute(
                select(
                    dia,
                    func.count().label("runs"),
                    func.coalesce(func.sum(Run.cost_usd), 0).label("custo"),
                    func.count(Run.cost_usd).label("com_custo"),
                    func.count().filter(Run.status == "failed").label("erros"),
                )
                .where(*filtros)
                .group_by(dia)
                .order_by(dia)
            )
        ).all()
    }
    hoje = datetime.now(UTC).date()
    series = []
    for n in range(dias - 1, -1, -1):
        data = hoje - timedelta(days=n)
        p = pontos.get(data)
        series.append(
            CostPoint(
                day=data,
                runs=int(p.runs) if p else 0,
                cost_usd=(Decimal(p.custo) if p and p.com_custo else None),
                errors=int(p.erros) if p else 0,
            )
        )

    # ─── Por agente ─────────────────────────────────────────────────────────
    por_agente = (
        await session.execute(
            select(
                Run.subject_id,
                Agent.slug,
                Agent.name,
                func.count().label("runs"),
                func.coalesce(func.sum(Run.cost_usd), 0).label("custo"),
                func.count(Run.cost_usd).label("com_custo"),
                func.count().filter(Run.status == "failed").label("erros"),
                func.avg(Run.duration_ms).label("media"),
            )
            .join(Agent, Agent.id == Run.subject_id)
            .where(*filtros, Run.subject_kind == "agent")
            .group_by(Run.subject_id, Agent.slug, Agent.name)
            .order_by(func.coalesce(func.sum(Run.cost_usd), 0).desc())
        )
    ).all()

    # ─── Por modelo ─────────────────────────────────────────────────────────
    # Vem dos spans: o run não guarda qual modelo respondeu, e com fallback um
    # único run pode ter passado por dois provedores.
    modelo = Span.attributes["model"].astext.label("modelo")
    provedor = Span.attributes["provider"].astext.label("provedor")
    por_modelo = (
        await session.execute(
            select(
                modelo,
                provedor,
                func.count().label("chamadas"),
                func.coalesce(func.sum(Span.tokens_in), 0).label("tin"),
                func.coalesce(func.sum(Span.tokens_out), 0).label("tout"),
                func.coalesce(func.sum(Span.cost_usd), 0).label("custo"),
                func.count(Span.cost_usd).label("com_custo"),
                func.count().filter(Span.status == "error").label("erros"),
            )
            .join(Run, Run.id == Span.run_id)
            .where(*filtros, Span.kind == "llm", modelo.isnot(None))
            .group_by(modelo, provedor)
            .order_by(func.coalesce(func.sum(Span.cost_usd), 0).desc())
        )
    ).all()

    # ─── Por origem ─────────────────────────────────────────────────────────
    por_origem = (
        await session.execute(
            select(
                Run.trigger_source,
                func.count().label("runs"),
                func.coalesce(func.sum(Run.cost_usd), 0).label("custo"),
                func.count(Run.cost_usd).label("com_custo"),
            )
            .where(*filtros)
            .group_by(Run.trigger_source)
            .order_by(func.count().desc())
        )
    ).all()

    return MetricsOverview(
        window=window,
        days=dias,
        since=desde,
        totals=totals,
        series=series,
        by_agent=[
            AgentCost(
                agent_id=linha_a.subject_id,
                slug=linha_a.slug,
                name=linha_a.name,
                runs=int(linha_a.runs),
                cost_usd=Decimal(linha_a.custo) if linha_a.com_custo else None,
                runs_without_cost=int(linha_a.runs) - int(linha_a.com_custo),
                errors=int(linha_a.erros),
                avg_ms=int(linha_a.media) if linha_a.media is not None else None,
            )
            for linha_a in por_agente
        ],
        by_model=[
            ModelCost(
                model_ref=linha_m.modelo,
                provider=linha_m.provedor or "—",
                calls=int(linha_m.chamadas),
                tokens_in=int(linha_m.tin),
                tokens_out=int(linha_m.tout),
                cost_usd=Decimal(linha_m.custo) if linha_m.com_custo else None,
                calls_without_cost=int(linha_m.chamadas) - int(linha_m.com_custo),
                errors=int(linha_m.erros),
            )
            for linha_m in por_modelo
        ],
        by_trigger=[
            TriggerCost(
                source=linha_t.trigger_source,
                runs=int(linha_t.runs),
                cost_usd=Decimal(linha_t.custo) if linha_t.com_custo else None,
            )
            for linha_t in por_origem
        ],
    )
