"""API do pipeline de criação de agentes (ADR-0028).

A criação é **assíncrona** porque envolve dezenas de chamadas de LLM: o POST
devolve um identificador na hora, e o progresso é acompanhado por SSE.
"""

import json
from collections.abc import AsyncIterator
from uuid import UUID

from fastapi import APIRouter, status
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from ai_hub.api import errors
from ai_hub.api.deps import CurrentPrincipal, Db
from ai_hub.api.v1.schemas import (
    AgentCreationRequest,
    Page,
    PipelineAnswers,
    PipelineDetail,
    PipelineOut,
    PipelineStepOut,
)
from ai_hub.db.models import Agent, AgentPipeline, PipelineStep
from ai_hub.db.session import get_sessionmaker
from ai_hub.logging import get_logger
from ai_hub.pipeline.orchestrator import create_pipeline, run_pipeline

router = APIRouter(prefix="/agent-creations", tags=["criação de agentes"])
log = get_logger(__name__)


async def _to_out(session: Db, pipeline: AgentPipeline, *, detail: bool = False) -> PipelineDetail:
    # PipelineDetail estende PipelineOut: devolver sempre o tipo mais amplo e
    # deixar o FastAPI podar pelo response_model evita dois caminhos de
    # serialização que podem divergir.
    out = PipelineDetail.model_validate(pipeline)
    if not detail:
        out.blueprint = None
        out.specification = None
    out.steps = [PipelineStepOut.model_validate(s) for s in pipeline.steps]
    if pipeline.agent_id:
        agente = await session.get(Agent, pipeline.agent_id)
        if agente:
            out.agent_slug = agente.slug
            out.url_path = agente.url_path
    return out


async def _load(session: Db, principal: CurrentPrincipal, pipeline_id: UUID) -> AgentPipeline:
    pipeline = (
        await session.execute(
            select(AgentPipeline)
            .options(selectinload(AgentPipeline.steps))
            .where(
                AgentPipeline.id == pipeline_id,
                AgentPipeline.workspace_id == principal.workspace_id,
            )
        )
    ).scalar_one_or_none()
    if pipeline is None:
        raise errors.not_found("Criação de agente", str(pipeline_id))
    return pipeline


def _sse(payload: dict[str, object]) -> str:
    tipo = payload.get("type", "message")
    return f"event: {tipo}\ndata: {json.dumps(payload, ensure_ascii=False, default=str)}\n\n"


async def _stream(pipeline_id: UUID) -> AsyncIterator[str]:
    """Executa o pipeline numa sessão própria.

    Desacoplada da sessão do request: o processo vive minutos, e a sessão do
    handler já terá sido fechada bem antes do último evento.
    """
    async with get_sessionmaker()() as session:
        pipeline = (
            await session.execute(
                select(AgentPipeline)
                .options(selectinload(AgentPipeline.steps))
                .where(AgentPipeline.id == pipeline_id)
            )
        ).scalar_one_or_none()
        if pipeline is None:
            yield _sse({"type": "pipeline_failed", "message": "pipeline não encontrado"})
            return
        try:
            async for evento in run_pipeline(session, pipeline):
                yield _sse(evento)
        except Exception as exc:
            log.exception("pipeline estourou", pipeline=str(pipeline_id))
            await session.rollback()
            yield _sse({"type": "pipeline_failed", "message": str(exc)[:300]})


@router.post(
    "",
    response_model=PipelineOut,
    status_code=status.HTTP_201_CREATED,
    summary="Iniciar a criação de um agente",
)
async def create(
    payload: AgentCreationRequest, session: Db, principal: CurrentPrincipal
) -> PipelineOut:
    """Cria o pipeline. A execução começa quando alguém abre o `/events`.

    Separar criação de execução permite que a interface mostre as nove etapas
    antes de a primeira rodar, e que uma queda de conexão não perca o
    processo.
    """
    principal.require_role("platform", "builder")
    if payload.enhance_agent_id is not None:
        alvo = await session.get(Agent, payload.enhance_agent_id)
        if alvo is None or alvo.workspace_id != principal.workspace_id:
            raise errors.not_found("Agente", str(payload.enhance_agent_id))

    try:
        pipeline = await create_pipeline(
            session,
            workspace_id=principal.workspace_id,
            description=payload.description,
            created_by=principal.user_id,
            max_cost_usd=round(payload.max_cost_usd, 6),  # type: ignore[arg-type]
            preferences=payload.preferences,
            enhance_agent_id=payload.enhance_agent_id,
        )
    except ValueError as exc:
        raise errors.conflict(str(exc)) from exc
    await session.commit()
    pipeline = await _load(session, principal, pipeline.id)
    return await _to_out(session, pipeline)


@router.get("", response_model=Page[PipelineOut], summary="Listar criações")
async def listar(session: Db, principal: CurrentPrincipal) -> Page[PipelineOut]:
    pipelines = list(
        (
            await session.execute(
                select(AgentPipeline)
                .options(selectinload(AgentPipeline.steps))
                .where(AgentPipeline.workspace_id == principal.workspace_id)
                .order_by(AgentPipeline.created_at.desc())
                .limit(50)
            )
        ).scalars()
    )
    total = (
        await session.execute(
            select(func.count())
            .select_from(AgentPipeline)
            .where(AgentPipeline.workspace_id == principal.workspace_id)
        )
    ).scalar_one()
    return Page[PipelineOut](data=[await _to_out(session, p) for p in pipelines], total=int(total))


@router.get("/{pipeline_id}", response_model=PipelineDetail, summary="Detalhar criação")
async def detalhar(pipeline_id: UUID, session: Db, principal: CurrentPrincipal) -> PipelineDetail:
    pipeline = await _load(session, principal, pipeline_id)
    return await _to_out(session, pipeline, detail=True)


@router.get("/{pipeline_id}/events", summary="Acompanhar o progresso (SSE)")
async def eventos(pipeline_id: UUID, session: Db, principal: CurrentPrincipal) -> StreamingResponse:
    """Executa (ou retoma) o pipeline e transmite o progresso.

    Retomável por desenho: etapas já concluídas são puladas, e reconectar
    depois de uma queda continua de onde parou em vez de recomeçar.
    """
    pipeline = await _load(session, principal, pipeline_id)
    if pipeline.status in ("succeeded", "failed", "cancelled"):
        raise errors.conflict(f"Esta criação já terminou com status '{pipeline.status}'.")
    return StreamingResponse(
        _stream(pipeline.id),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post(
    "/{pipeline_id}/answers",
    response_model=PipelineOut,
    summary="Responder as perguntas pendentes",
)
async def responder(
    pipeline_id: UUID,
    payload: PipelineAnswers,
    session: Db,
    principal: CurrentPrincipal,
) -> PipelineOut:
    """Guarda as respostas e libera o pipeline.

    A etapa que bloqueou volta para `pending` e roda de novo já com as
    respostas no contexto — não se perde o que as anteriores produziram.
    """
    pipeline = await _load(session, principal, pipeline_id)
    if pipeline.status != "awaiting_input":
        raise errors.conflict(
            f"Esta criação não está esperando resposta (status '{pipeline.status}')."
        )

    pendentes = {str(q.get("id")) for q in pipeline.open_questions}
    desconhecidas = set(payload.answers) - pendentes
    if desconhecidas:
        raise errors.conflict(f"Perguntas desconhecidas: {', '.join(sorted(desconhecidas))}.")
    faltando = pendentes - set(payload.answers)
    if faltando:
        raise errors.conflict(f"Faltam respostas para: {', '.join(sorted(faltando))}.")

    pipeline.answers = {**(pipeline.answers or {}), **payload.answers}
    pipeline.open_questions = []
    pipeline.status = "queued"
    for etapa in pipeline.steps:
        if etapa.status == "awaiting_input":
            etapa.status = "pending"
            etapa.attempts = 0
    await session.commit()
    await session.refresh(pipeline)
    return await _to_out(session, pipeline)


@router.post("/{pipeline_id}/cancel", response_model=PipelineOut, summary="Cancelar a criação")
async def cancelar(pipeline_id: UUID, session: Db, principal: CurrentPrincipal) -> PipelineOut:
    pipeline = await _load(session, principal, pipeline_id)
    if pipeline.status in ("succeeded", "failed", "cancelled"):
        raise errors.conflict(f"Já terminou com status '{pipeline.status}'.")
    pipeline.status = "cancelled"
    await session.commit()
    await session.refresh(pipeline)
    return await _to_out(session, pipeline)


@router.post("/{pipeline_id}/retry", response_model=PipelineOut, summary="Retomar a criação")
async def retomar(pipeline_id: UUID, session: Db, principal: CurrentPrincipal) -> PipelineOut:
    """Volta um pipeline falho para a fila, a partir da etapa que quebrou.

    O orquestrador sempre soube retomar — artefatos de etapa concluída ficam
    no banco e são reaproveitados — mas nada disparava a retomada, então a
    capacidade existia sem porta de entrada. Quem perdia um pipeline na
    oitava etapa por uma indisponibilidade de provedor recomeçava do zero,
    pagando de novo pelas sete anteriores.

    Só a etapa que falhou volta a `pending`, com as tentativas zeradas: as
    concluídas são puladas na próxima passada.
    """
    principal.require_role("platform", "builder")
    pipeline = await _load(session, principal, pipeline_id)
    if pipeline.status != "failed":
        raise errors.conflict(
            f"Só um pipeline com falha pode ser retomado; este está em '{pipeline.status}'."
        )

    etapas = list(
        (
            await session.execute(
                select(PipelineStep).where(PipelineStep.pipeline_id == pipeline.id)
            )
        ).scalars()
    )
    reiniciadas = [e for e in etapas if e.status in ("failed", "running")]
    for etapa in reiniciadas:
        etapa.status = "pending"
        etapa.attempts = 0
        etapa.error = None
        etapa.started_at = None
        etapa.finished_at = None

    pipeline.status = "queued"
    pipeline.error = None
    pipeline.finished_at = None
    await session.commit()
    await session.refresh(pipeline)
    log.info(
        "pipeline retomado",
        pipeline=str(pipeline.id),
        etapas=[e.name for e in reiniciadas],
    )
    return await _to_out(session, pipeline)
