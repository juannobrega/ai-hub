"""Execuções e traces.

O trace é tela de produto: é com ele que alguém responde "por que o agente
respondeu isso?" sem abrir o banco (ADR-0006). Por isso o span guarda o
prompt exato enviado ao provedor, e não um resumo.
"""

from uuid import UUID

from fastapi import APIRouter, Query
from sqlalchemy import func, select

from ai_hub.api import errors
from ai_hub.api.deps import CurrentPrincipal, Db
from ai_hub.api.v1.schemas import Page, RunDetail, RunOut, SpanOut
from ai_hub.db.models import Agent, Run, Span

router = APIRouter(prefix="/runs", tags=["execuções"])


async def _with_subject(session: Db, run: Run) -> RunOut:
    out = RunOut.model_validate(run)
    if run.subject_kind == "agent":
        agente = await session.get(Agent, run.subject_id)
        out.subject_name = agente.name if agente else None
    return out


@router.get("", response_model=Page[RunOut], summary="Listar execuções")
async def list_runs(
    session: Db,
    principal: CurrentPrincipal,
    kind: str | None = Query(default=None),
    status_: str | None = Query(default=None, alias="status"),
    subject_id: UUID | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
) -> Page[RunOut]:
    filtros = [Run.workspace_id == principal.workspace_id]
    if kind:
        filtros.append(Run.kind == kind)
    if status_:
        filtros.append(Run.status == status_)
    if subject_id:
        filtros.append(Run.subject_id == subject_id)

    runs = list(
        (
            await session.execute(
                select(Run).where(*filtros).order_by(Run.queued_at.desc()).limit(limit)
            )
        ).scalars()
    )
    total = (
        await session.execute(select(func.count()).select_from(Run).where(*filtros))
    ).scalar_one()
    return Page[RunOut](data=[await _with_subject(session, r) for r in runs], total=int(total))


@router.get("/{run_id}", response_model=RunDetail, summary="Detalhar execução com o trace")
async def get_run(run_id: UUID, session: Db, principal: CurrentPrincipal) -> RunDetail:
    run = await session.get(Run, run_id)
    if run is None or run.workspace_id != principal.workspace_id:
        raise errors.not_found("Execução", str(run_id))

    spans = list(
        (
            await session.execute(select(Span).where(Span.run_id == run.id).order_by(Span.sequence))
        ).scalars()
    )
    base = await _with_subject(session, run)
    detalhe = RunDetail.model_validate({**base.model_dump(), "spans": []})
    detalhe.spans = [SpanOut.model_validate(s) for s in spans]
    return detalhe
