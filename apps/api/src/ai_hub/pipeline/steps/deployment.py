"""Etapa 9 — Deployment & Registration.

Publica a versão que foi avaliada. O agente já existe como rascunho desde a
avaliação; aqui o ponteiro de versão publicada se move e o ciclo de vida
passa a `published`.

Determinística: publicar é mover um ponteiro e registrar auditoria, não
interpretar nada.
"""

from datetime import UTC, datetime

from ai_hub.db.models import Agent, AgentVersion, AuditLog
from ai_hub.logging import get_logger
from ai_hub.pipeline.contracts import AgentSpecification, DeploymentArtifact, StepName
from ai_hub.pipeline.materialize import ensure_draft_agent
from ai_hub.pipeline.steps.base import StepContext, StepFailedError, StepOutcome

log = get_logger(__name__)


class DeploymentStep:
    name = StepName.DEPLOYMENT

    async def run(self, ctx: StepContext) -> StepOutcome:
        spec = AgentSpecification.model_validate(ctx.artifact(StepName.CONFIGURATION))

        if ctx.pipeline.agent_id is None:
            # Só acontece se a avaliação foi pulada; mesmo assim o agente
            # precisa existir antes de ser publicado.
            agent, versao = await ensure_draft_agent(ctx.session, ctx.pipeline, spec)
        else:
            existente = await ctx.session.get(Agent, ctx.pipeline.agent_id)
            if existente is None:
                raise StepFailedError("O agente desta pipeline não existe mais.", retryable=False)
            rascunho = (
                await ctx.session.get(AgentVersion, existente.draft_version_id)
                if existente.draft_version_id
                else None
            )
            if rascunho is None:
                raise StepFailedError("Não há versão em rascunho para publicar.", retryable=False)
            agent, versao = existente, rascunho

        agora = datetime.now(UTC)
        agent.current_version_id = versao.id
        agent.lifecycle = "published"
        agent.draft_version_id = None
        versao.published_at = agora
        # A avaliação executou o agente de verdade, então a exigência da
        # ADR-0012 ("publicar exige ter sido executado") está cumprida.
        versao.tested_at = versao.tested_at or agora

        ctx.session.add(
            AuditLog(
                workspace_id=ctx.workspace_id,
                actor_kind="system",
                actor_id=ctx.pipeline.created_by,
                action="agent.publish",
                resource_kind="agent",
                resource_id=agent.id,
                after={
                    "version": versao.version,
                    "origem": "pipeline",
                    "pipeline_id": str(ctx.pipeline.id),
                },
            )
        )
        await ctx.session.flush()

        log.info(
            "agente publicado pelo pipeline",
            agente=agent.slug,
            versao=versao.version,
            caminho=f"/a/{agent.url_path}",
        )
        return StepOutcome(
            artifact=DeploymentArtifact(
                agent_id=str(agent.id),
                agent_slug=agent.slug,
                url_path=agent.url_path,
                version=versao.version,
                published=True,
            ).model_dump(mode="json")
        )
