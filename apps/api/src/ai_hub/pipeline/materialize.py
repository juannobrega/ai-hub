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

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ai_hub.db.models import Agent, AgentPipeline, AgentVersion, Model
from ai_hub.domain.changelog import Snapshot, diff, summarize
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


def capabilities_of(blueprint: dict[str, object] | None) -> tuple[str, ...]:
    """As capacidades de uma versão são os requisitos funcionais do blueprint.

    É a lista que o pipeline produz respondendo "o que o agente precisa saber
    fazer", então é também a resposta certa para "o que esta versão ganhou".
    """
    if not isinstance(blueprint, dict):
        return ()
    requisitos = blueprint.get("requirements")
    if not isinstance(requisitos, dict):
        return ()
    funcionais = requisitos.get("functional")
    if not isinstance(funcionais, list):
        return ()
    return tuple(str(f) for f in funcionais)


async def snapshot_of(session: AsyncSession, versao: AgentVersion) -> Snapshot:
    """Snapshot de uma versão já gravada, para comparar com a próxima."""
    modelo = await session.get(Model, versao.model_id)
    return Snapshot(
        capabilities=capabilities_of(versao.blueprint),
        model_ref=modelo.model_ref if modelo else "",
        fallbacks=tuple(str(m) for m in versao.fallback_model_ids),
        tools=tuple(str(t.get("tool", "")) for t in versao.tool_bindings),
        limits=dict(versao.limits),
        params=dict(versao.params),
        prompt=versao.system_prompt,
    )


def snapshot_of_spec(spec: AgentSpecification, blueprint: dict[str, object] | None) -> Snapshot:
    return Snapshot(
        capabilities=capabilities_of(blueprint),
        model_ref=spec.model.model_ref,
        fallbacks=tuple(spec.model.fallback_model_ids),
        tools=tuple(t.tool for t in spec.tools),
        limits={
            "max_iterations": spec.execution.max_iterations,
            "timeout_s": spec.execution.timeout_s,
            "max_cost_usd": spec.execution.max_cost_usd,
        },
        params=dict(spec.model.parameters),
        prompt=spec.instructions.system,
    )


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

    anterior = (
        await session.execute(
            select(AgentVersion)
            .where(AgentVersion.agent_id == agent.id)
            .order_by(AgentVersion.version.desc())
            .limit(1)
        )
    ).scalar_one_or_none()

    # Versão que não muda nada não deve existir: polui a linha do tempo e faz
    # o histórico mentir sobre quantas vezes o agente evoluiu. Aconteceu de
    # verdade — uma volta de otimização gerou uma v2 idêntica à v1 em todos os
    # campos, inclusive no md5 da especificação.
    mudanca = diff(
        await snapshot_of(session, anterior) if anterior else None,
        snapshot_of_spec(spec, pipeline.blueprint),
    )
    if anterior is not None and mudanca.empty:
        log.info(
            "otimização não alterou nada; versão reaproveitada",
            agente=agent.slug,
            versao=anterior.version,
        )
        agent.draft_version_id = anterior.id
        return agent, anterior

    numero = (anterior.version if anterior else 0) + 1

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
        changelog=summarize(mudanca, first=anterior is None),
        created_by=pipeline.created_by,
    )
    session.add(versao)
    await session.flush()
    agent.draft_version_id = versao.id
    return agent, versao
