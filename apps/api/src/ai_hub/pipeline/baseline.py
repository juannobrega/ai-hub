"""Contexto de evolução: o agente que já existe, quando o pipeline o evolui.

Evoluir um agente é rodar o mesmo pipeline com uma restrição a mais — o
resultado precisa **conter** o que o agente já fazia. Sem essa restrição
explícita, o modelo recebe "adicione consultoria" e projeta um agente só de
consultoria, porque é o que o pedido diz. O agente perderia capacidades sem
ninguém pedir, e a linha do tempo registraria a perda como se fosse decisão.

Por isso o baseline entra como contexto nas etapas de intenção e de
requisitos, com instrução de preservar o que existe.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ai_hub.db.models import Agent, AgentVersion, Model

INSTRUCAO = """Este pedido EVOLUI um agente que já existe e está em produção.

O contexto traz `agente_atual` com o que ele já faz hoje. Regras:

- Os requisitos funcionais que você produzir devem INCLUIR as capacidades
  atuais, além da capacidade nova pedida. Remover uma capacidade existente é
  uma decisão que o usuário não pediu.
- Se o pedido novo conflita com o que o agente faz hoje — por exemplo, exige
  formato de saída incompatível — não resolva sozinho: registre como
  `open_question` crítica.
- Reaproveite a formulação das capacidades atuais quando elas não mudarem.
  Reescrever o que não mudou polui o histórico de versões com diferenças que
  não são diferenças."""


async def load_baseline(session: AsyncSession, agent_id: Any) -> dict[str, Any] | None:
    """Fotografia do agente a evoluir, pronta para ir no contexto do modelo.

    Usa a versão **publicada** quando existe, e não o rascunho: evoluir
    significa partir do que está no ar.
    """
    agent = await session.get(Agent, agent_id)
    if agent is None:
        return None
    version_id = agent.current_version_id or agent.draft_version_id
    if version_id is None:
        return None
    versao = await session.get(AgentVersion, version_id)
    if versao is None:
        return None

    capacidades: list[str] = []
    if isinstance(versao.blueprint, dict):
        requisitos = versao.blueprint.get("requirements")
        if isinstance(requisitos, dict) and isinstance(requisitos.get("functional"), list):
            capacidades = [str(f) for f in requisitos["functional"]]

    modelo = await session.get(Model, versao.model_id)
    return {
        "agent_id": str(agent.id),
        "slug": agent.slug,
        "nome": agent.name,
        "descricao": agent.description,
        "versao": versao.version,
        "capacidades_atuais": capacidades,
        "ferramentas_atuais": [str(t.get("tool", "")) for t in versao.tool_bindings],
        "modelo_atual": modelo.model_ref if modelo else None,
        "instrucoes_atuais": versao.system_prompt,
    }


def baseline_of(pipeline: Any) -> dict[str, Any] | None:
    """Lê o baseline guardado nas preferências do pipeline."""
    preferencias = getattr(pipeline, "preferences", None)
    if not isinstance(preferencias, dict):
        return None
    base = preferencias.get("baseline")
    return base if isinstance(base, dict) else None


def apply_to(system: str, pipeline: Any) -> str:
    """Acrescenta a instrução de evolução ao prompt da etapa, se for o caso."""
    return f"{system}\n\n{INSTRUCAO}" if baseline_of(pipeline) else system
