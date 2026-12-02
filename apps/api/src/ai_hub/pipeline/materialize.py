"""Materializa a Specification como agente em rascunho.

Acontece **antes** da avaliação, não depois: a especificação é clara em que
um agente tecnicamente válido não é necessariamente funcional, e a única
forma honesta de testar é executar o agente de verdade, pelo mesmo runtime
que atenderá os usuários. Testar uma simulação do agente testaria a
simulação.

O agente nasce `draft` e só vira `published` na etapa de publicação.
"""

import re
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ai_hub.db.models import Agent, AgentPipeline, AgentVersion
from ai_hub.logging import get_logger
from ai_hub.pipeline.contracts import AgentSpecification

log = get_logger(__name__)


def slugify(texto: str) -> str:
    base = (
        texto.lower()
        .replace("ã", "a")
        .replace("á", "a")
        .replace("â", "a")
        .replace("à", "a")
        .replace("é", "e")
        .replace("ê", "e")
        .replace("í", "i")
        .replace("ó", "o")
        .replace("ô", "o")
        .replace("õ", "o")
        .replace("ú", "u")
        .replace("ü", "u")
        .replace("ç", "c")
    )
    base = re.sub(r"[^a-z0-9]+", "-", base).strip("-")
    return base[:60] or "agente"


async def _unique_slug(session: AsyncSession, workspace_id: UUID, desejado: str) -> str:
    """Slug livre. Sufixo numérico em vez de erro: o pipeline não deve falhar
    porque já existe um agente com nome parecido."""
    candidato = desejado
    for tentativa in range(2, 50):
        existe = (
            await session.execute(
                select(Agent.id).where(Agent.workspace_id == workspace_id, Agent.slug == candidato)
            )
        ).scalar_one_or_none()
        if existe is None:
            return candidato
        candidato = f"{desejado}-{tentativa}"
    raise RuntimeError("não foi possível achar um slug livre")


async def ensure_draft_agent(
    session: AsyncSession, pipeline: AgentPipeline, spec: AgentSpecification
) -> tuple[Agent, AgentVersion]:
    """Cria ou atualiza o agente em rascunho desta pipeline.

    Chamada mais de uma vez quando há volta de otimização: nesse caso cria
    uma **versão nova**, nunca sobrescreve a anterior — versão é imutável
    (ADR-0005), e comparar v1 com v2 é como se audita o que a otimização fez.
    """
    agent: Agent | None = None
    if pipeline.agent_id is not None:
        agent = await session.get(Agent, pipeline.agent_id)

    if agent is None:
        slug = await _unique_slug(session, pipeline.workspace_id, slugify(spec.identity.name))
        agent = Agent(
            workspace_id=pipeline.workspace_id,
            slug=slug,
            url_path=slug,
            name=spec.identity.name,
            description=spec.identity.description,
            lifecycle="draft",
            tags=[spec.identity.category] if spec.identity.category else [],
            created_by=pipeline.created_by,
        )
        session.add(agent)
        await session.flush()
        pipeline.agent_id = agent.id
        log.info("agente materializado", slug=agent.slug, pipeline=str(pipeline.id))
    else:
        agent.name = spec.identity.name
        agent.description = spec.identity.description

    numero = (
        (
            await session.execute(
                select(func.max(AgentVersion.version)).where(AgentVersion.agent_id == agent.id)
            )
        ).scalar_one()
        or 0
    ) + 1

    versao = AgentVersion(
        agent_id=agent.id,
        version=numero,
        system_prompt=spec.instructions.system,
        model_id=UUID(spec.model.model_id),
        fallback_model_ids=[UUID(m) for m in spec.model.fallback_model_ids],
        params=spec.model.parameters,
        limits={
            "max_iterations": spec.execution.max_iterations,
            "timeout_s": spec.execution.timeout_s,
            "max_cost_usd": spec.execution.max_cost_usd,
        },
        tool_bindings=[{"tool": t.tool, "approval": t.approval} for t in spec.tools],
        memory_bindings=[],
        specification=spec.model_dump(mode="json", by_alias=True),
        blueprint=pipeline.blueprint,
        pipeline_id=pipeline.id,
        changelog=(
            "Gerada pelo pipeline de criação."
            if numero == 1
            else "Ajustada pela otimização do pipeline."
        ),
        created_by=pipeline.created_by,
    )
    session.add(versao)
    await session.flush()
    agent.draft_version_id = versao.id
    return agent, versao
