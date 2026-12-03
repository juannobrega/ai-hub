"""Orquestrador do pipeline de criação.

Controla o fluxo; a lógica de cada etapa vive na etapa. As responsabilidades
aqui são: ordem, estado, persistência de artefatos, retomada, teto de custo e
eventos.

Três decisões que valem explicação:

1. **Artefato de etapa concluída é persistido e reaproveitado.** Retomar um
   pipeline não repete a análise de intenção só porque a avaliação falhou.
2. **O teto de custo é do pipeline**, verificado antes de cada etapa. São
   dezenas de chamadas de LLM, e o teto do agente não cobre o processo que o
   cria.
3. **A volta de otimização tem teto.** Sem ele, um agente que nunca passa
   gera um laço que só para quando alguém olha a fatura.
"""

from collections.abc import AsyncIterator
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ai_hub.db.models import AgentPipeline, PipelineStep
from ai_hub.domain.ids import uuid7
from ai_hub.logging import get_logger
from ai_hub.pipeline.baseline import load_baseline
from ai_hub.pipeline.contracts import (
    STEP_LABELS,
    STEP_ORDER,
    Blueprint,
    EvaluationArtifact,
    StepName,
    ValidationArtifact,
)
from ai_hub.pipeline.llm import StepLLMError, pick_worker_model
from ai_hub.pipeline.steps.architecture import ArchitectureStep
from ai_hub.pipeline.steps.base import Step, StepBlockedError, StepContext, StepFailedError
from ai_hub.pipeline.steps.configuration import ConfigurationStep
from ai_hub.pipeline.steps.deployment import DeploymentStep
from ai_hub.pipeline.steps.discovery import DiscoveryStep
from ai_hub.pipeline.steps.evaluation import EvaluationStep
from ai_hub.pipeline.steps.feasibility import FeasibilityStep
from ai_hub.pipeline.steps.intent import IntentStep
from ai_hub.pipeline.steps.optimization import MAX_ROUNDS, OptimizationStep
from ai_hub.pipeline.steps.requirements import RequirementsStep
from ai_hub.pipeline.steps.validation import ValidationStep

log = get_logger(__name__)

STEPS: dict[StepName, Step] = {
    StepName.INTENT: IntentStep(),
    StepName.FEASIBILITY: FeasibilityStep(),
    StepName.REQUIREMENTS: RequirementsStep(),
    StepName.ARCHITECTURE: ArchitectureStep(),
    StepName.DISCOVERY: DiscoveryStep(),
    StepName.CONFIGURATION: ConfigurationStep(),
    StepName.VALIDATION: ValidationStep(),
    StepName.EVALUATION: EvaluationStep(),
    StepName.OPTIMIZATION: OptimizationStep(),
    StepName.DEPLOYMENT: DeploymentStep(),
}

MAX_ATTEMPTS_PER_STEP = 2


def event(tipo: str, **dados: Any) -> dict[str, Any]:
    return {"type": tipo, **dados}


async def create_pipeline(
    session: AsyncSession,
    *,
    workspace_id: UUID,
    description: str,
    created_by: UUID | None,
    max_cost_usd: Decimal = Decimal("1.00"),
    preferences: dict[str, Any] | None = None,
    enhance_agent_id: UUID | None = None,
) -> AgentPipeline:
    """Cria o pipeline com todas as etapas em `pending`.

    As etapas são criadas de uma vez para que a interface possa mostrar o
    caminho inteiro desde o início — barra de progresso que descobre os
    passos conforme avança não informa quanto falta.

    Com `enhance_agent_id`, o pipeline evolui um agente existente em vez de
    criar outro: `agent_id` já nasce preenchido, de modo que a materialização
    grava uma **versão nova** no mesmo agente, e o baseline entra nas
    preferências para que as etapas preservem o que ele já fazia.
    """
    preferencias = dict(preferences or {})
    if enhance_agent_id is not None:
        base = await load_baseline(session, enhance_agent_id)
        if base is None:
            raise ValueError("agente a evoluir não tem versão para servir de base")
        preferencias["baseline"] = base

    pipeline = AgentPipeline(
        id=uuid7(),
        workspace_id=workspace_id,
        description=description,
        preferences=preferencias,
        status="queued",
        created_by=created_by,
        max_cost_usd=max_cost_usd,
        agent_id=enhance_agent_id,
    )
    session.add(pipeline)
    await session.flush()

    for posicao, nome in enumerate(STEP_ORDER, start=1):
        session.add(
            PipelineStep(
                id=uuid7(),
                pipeline_id=pipeline.id,
                name=str(nome),
                position=posicao,
                status="pending",
            )
        )
    await session.flush()
    return pipeline


async def _load_steps(session: AsyncSession, pipeline_id: UUID) -> dict[str, PipelineStep]:
    linhas = (
        await session.execute(
            select(PipelineStep)
            .where(PipelineStep.pipeline_id == pipeline_id)
            .order_by(PipelineStep.position)
        )
    ).scalars()
    return {s.name: s for s in linhas}


def _accumulate(pipeline: AgentPipeline, step: PipelineStep) -> None:
    pipeline.tokens_in += step.tokens_in
    pipeline.tokens_out += step.tokens_out
    if step.cost_usd is not None:
        pipeline.cost_usd = (pipeline.cost_usd or Decimal(0)) + step.cost_usd


async def run_pipeline(
    session: AsyncSession, pipeline: AgentPipeline
) -> AsyncIterator[dict[str, Any]]:
    """Executa o pipeline, emitindo eventos de progresso.

    Retomável: etapas já concluídas são puladas e seus artefatos
    reaproveitados.
    """
    registros = await _load_steps(session, pipeline.id)
    artefatos: dict[str, Any] = {
        nome: reg.artifact for nome, reg in registros.items() if reg.artifact is not None
    }

    try:
        worker = await pick_worker_model(session, pipeline.workspace_id)
    except StepLLMError as exc:
        pipeline.status = "failed"
        pipeline.error = {"kind": "no_model", "message": str(exc)}
        pipeline.finished_at = datetime.now(UTC)
        await session.commit()
        yield event("pipeline_failed", message=str(exc))
        return

    pipeline.status = "running"
    pipeline.started_at = pipeline.started_at or datetime.now(UTC)
    await session.commit()

    yield event(
        "pipeline_started",
        pipeline_id=str(pipeline.id),
        worker_model=worker.model_ref,
        steps=[{"name": str(n), "label": STEP_LABELS[n]} for n in STEP_ORDER],
    )

    rounds = 0
    indice = 0
    ordem = list(STEP_ORDER)

    while indice < len(ordem):
        nome = ordem[indice]
        registro = registros.get(str(nome))
        if registro is None:
            # Etapa acrescentada ao pipeline depois que este foi criado. Sem
            # isto, acrescentar uma etapa quebra todo pipeline em andamento
            # com KeyError — e a etapa nova nunca roda nos antigos, que é o
            # oposto do que acrescentá-la pretendia.
            registro = PipelineStep(
                id=uuid7(),
                pipeline_id=pipeline.id,
                name=str(nome),
                position=indice + 1,
                status="pending",
            )
            session.add(registro)
            await session.flush()
            registros[str(nome)] = registro
            log.info(
                "etapa criada em pipeline existente", pipeline=str(pipeline.id), etapa=str(nome)
            )

        if registro.status == "completed" and registro.artifact is not None:
            artefatos[str(nome)] = registro.artifact
            yield event("step_skipped", step=str(nome), label=STEP_LABELS[nome])
            indice += 1
            continue

        # Teto do pipeline, antes de gastar.
        gasto = pipeline.cost_usd or Decimal(0)
        if gasto >= pipeline.max_cost_usd:
            pipeline.status = "failed"
            pipeline.error = {
                "kind": "budget_exceeded",
                "message": (
                    f"Teto de US$ {pipeline.max_cost_usd} atingido "
                    f"(gastos US$ {gasto}) antes da etapa '{STEP_LABELS[nome]}'."
                ),
            }
            pipeline.finished_at = datetime.now(UTC)
            await session.commit()
            yield event("pipeline_failed", message=pipeline.error["message"])
            return

        pipeline.current_step = str(nome)
        registro.status = "running"
        registro.attempts += 1
        registro.started_at = datetime.now(UTC)
        await session.commit()
        yield event("step_started", step=str(nome), label=STEP_LABELS[nome])

        ctx = StepContext(
            session=session,
            pipeline=pipeline,
            workspace_id=pipeline.workspace_id,
            worker_model=worker,
            artifacts=artefatos,
            answers=pipeline.answers or {},
        )

        try:
            resultado = await STEPS[nome].run(ctx)
        except StepBlockedError as bloqueio:
            registro.status = "awaiting_input"
            pipeline.status = "awaiting_input"
            pipeline.open_questions = bloqueio.questions
            await session.commit()
            yield event("input_required", step=str(nome), questions=bloqueio.questions)
            return
        except StepFailedError as falha:
            registro.error = {"message": str(falha), "retryable": falha.retryable}
            if falha.retryable and registro.attempts < MAX_ATTEMPTS_PER_STEP:
                registro.status = "pending"
                await session.commit()
                yield event("step_retry", step=str(nome), message=str(falha))
                continue
            registro.status = "failed"
            registro.finished_at = datetime.now(UTC)
            pipeline.status = "failed"
            pipeline.error = {"step": str(nome), "message": str(falha)}
            pipeline.finished_at = datetime.now(UTC)
            await session.commit()
            yield event("step_failed", step=str(nome), message=str(falha))
            yield event("pipeline_failed", message=str(falha))
            return
        except Exception as exc:
            log.exception("etapa estourou", etapa=str(nome))
            registro.status = "failed"
            registro.error = {"message": f"{type(exc).__name__}: {exc}"[:500]}
            registro.finished_at = datetime.now(UTC)
            pipeline.status = "failed"
            pipeline.error = {"step": str(nome), "message": str(exc)[:500]}
            pipeline.finished_at = datetime.now(UTC)
            await session.commit()
            yield event("pipeline_failed", step=str(nome), message=str(exc)[:300])
            return

        registro.status = "completed"
        registro.artifact = resultado.artifact
        registro.tokens_in = resultado.tokens_in
        registro.tokens_out = resultado.tokens_out
        registro.cost_usd = resultado.cost
        registro.model_ref = resultado.model_ref
        registro.finished_at = datetime.now(UTC)
        registro.duration_ms = (
            int((registro.finished_at - registro.started_at).total_seconds() * 1000)
            if registro.started_at
            else None
        )
        artefatos[str(nome)] = resultado.artifact
        _accumulate(pipeline, registro)

        # Consolida o Blueprint quando as quatro primeiras terminam.
        if nome is StepName.DISCOVERY:
            pipeline.blueprint = Blueprint.model_validate(
                {
                    "intent": artefatos[str(StepName.INTENT)],
                    "requirements": artefatos[str(StepName.REQUIREMENTS)],
                    "architecture": artefatos[str(StepName.ARCHITECTURE)],
                    "discovery": artefatos[str(StepName.DISCOVERY)],
                }
            ).model_dump(mode="json")
        if nome is StepName.CONFIGURATION:
            pipeline.specification = resultado.artifact

        await session.commit()
        yield event(
            "step_completed",
            step=str(nome),
            label=STEP_LABELS[nome],
            artifact=resultado.artifact,
            duration_ms=registro.duration_ms,
            cost_usd=str(resultado.cost) if resultado.cost is not None else None,
        )

        # ── Desvios de fluxo ────────────────────────────────────────────────

        if nome is StepName.VALIDATION:
            validacao = ValidationArtifact.model_validate(resultado.artifact)
            if validacao.status == "failed":
                motivos = "; ".join(c.detail for c in validacao.blocking)
                pipeline.status = "failed"
                pipeline.error = {"step": str(nome), "message": motivos}
                pipeline.finished_at = datetime.now(UTC)
                await session.commit()
                yield event("pipeline_failed", step=str(nome), message=motivos)
                return

        if nome is StepName.OPTIMIZATION:
            avaliacao = EvaluationArtifact.model_validate(artefatos[str(StepName.EVALUATION)])
            if avaliacao.status == "failed":
                if rounds >= MAX_ROUNDS:
                    motivo = (
                        f"O agente não passou nos testes após {rounds} tentativa(s) de "
                        f"ajuste. Nota {avaliacao.overall_score}. "
                        + "; ".join(avaliacao.issues[:3])
                    )
                    pipeline.status = "failed"
                    pipeline.error = {"step": str(nome), "message": motivo}
                    pipeline.finished_at = datetime.now(UTC)
                    await session.commit()
                    yield event("pipeline_failed", step=str(nome), message=motivo)
                    return

                rounds += 1
                # Volta para a configuração, limpando o que será refeito.
                for alvo in (StepName.CONFIGURATION, StepName.VALIDATION, StepName.EVALUATION):
                    registros[str(alvo)].status = "pending"
                    registros[str(alvo)].artifact = None
                    artefatos.pop(str(alvo), None)
                await session.commit()
                yield event("optimization_round", round=rounds, max_rounds=MAX_ROUNDS)
                indice = ordem.index(StepName.CONFIGURATION)
                continue

        indice += 1

    pipeline.status = "succeeded"
    pipeline.current_step = None
    pipeline.finished_at = datetime.now(UTC)
    await session.commit()

    publicacao = artefatos.get(str(StepName.DEPLOYMENT), {})
    yield event(
        "pipeline_succeeded",
        pipeline_id=str(pipeline.id),
        agent_id=publicacao.get("agent_id"),
        agent_slug=publicacao.get("agent_slug"),
        url_path=publicacao.get("url_path"),
        tokens_in=pipeline.tokens_in,
        tokens_out=pipeline.tokens_out,
        cost_usd=str(pipeline.cost_usd) if pipeline.cost_usd is not None else None,
    )
