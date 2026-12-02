"""Etapa 4 — Resource Discovery.

Casa o que a arquitetura pediu com o que **existe de verdade** na plataforma.

É determinística de propósito: nenhuma chamada de LLM. A escolha de modelo e
de ferramenta sai de consulta ao catálogo, porque a regra mais importante
desta etapa é nunca inventar recurso — e um modelo de linguagem inventa.
"""

from sqlalchemy import select

from ai_hub.db.models import Model, Provider
from ai_hub.logging import get_logger
from ai_hub.pipeline.contracts import (
    ArchitectureArtifact,
    DiscoveryArtifact,
    MissingResource,
    ResolvedTool,
    StepName,
)
from ai_hub.pipeline.selection import Tier, eligible, pick, pick_fallback
from ai_hub.pipeline.steps.base import StepContext, StepFailedError, StepOutcome
from ai_hub.runtime.tools import NATIVE_TOOLS

log = get_logger(__name__)

# Casa a necessidade descrita em linguagem comum com a ferramenta nativa.
# Palavras em português e inglês porque o modelo oscila entre os dois.
TOOL_HINTS: dict[str, tuple[str, ...]] = {
    "agora": ("data", "hora", "hoje", "dia", "prazo", "date", "time", "today", "deadline"),
    "calcular": (
        "calcul",
        "conta",
        "soma",
        "somar",
        "multiplic",
        "percentual",
        "porcentagem",
        "orçament",
        "orcament",
        "total",
        "math",
        "compute",
        "arithmetic",
        "budget",
    ),
}


def _match_tools(needs: list[str]) -> tuple[list[ResolvedTool], list[MissingResource]]:
    encontradas: dict[str, str] = {}
    nao_atendidas: list[MissingResource] = []

    for need in needs:
        alvo = need.lower()
        achou = False
        for nome, pistas in TOOL_HINTS.items():
            if nome in NATIVE_TOOLS and any(pista in alvo for pista in pistas):
                encontradas.setdefault(nome, need)
                achou = True
                break
        if not achou:
            nao_atendidas.append(
                MissingResource(
                    type="tool",
                    need=need,
                    reason=(
                        "Nenhuma ferramenta da plataforma atende a esta necessidade. "
                        "Ferramentas de catálogo (HTTP, OpenAPI, MCP) chegam numa "
                        "fase seguinte."
                    ),
                )
            )

    return (
        [ResolvedTool(name=n, reason=r) for n, r in encontradas.items()],
        nao_atendidas,
    )


async def _pick_model(
    ctx: StepContext, arquitetura: ArchitectureArtifact
) -> tuple[Model, list[Model], str]:
    """Escolhe o modelo no catálogo real, pela faixa que a arquitetura pediu.

    Nunca por nome: pedir um nome de modelo ao LLM convida à alucinação de
    modelos que não existem. A arquitetura declara capacidade e faixa; aqui
    isso vira uma consulta.
    """
    disponiveis = list(
        (
            await ctx.session.execute(
                select(Model)
                .join(Provider, Provider.id == Model.provider_id)
                .where(
                    Provider.workspace_id == ctx.workspace_id,
                    Provider.enabled.is_(True),
                    Provider.archived_at.is_(None),
                    Model.enabled.is_(True),
                    Model.deprecated_at.is_(None),
                    Model.modality == "chat",
                )
            )
        ).scalars()
    )
    if not disponiveis:
        raise StepFailedError(
            "Nenhum modelo habilitado no workspace. Configure um provedor e "
            "habilite ao menos um modelo em Configurações → Provedores.",
            retryable=False,
        )

    precisa_tools = bool(arquitetura.tools_needed) or "tools" in arquitetura.model.capability_needs
    candidatos = (
        eligible(disponiveis, arquitetura.model.capability_needs, needs_tools=precisa_tools)
        or disponiveis
    )

    faixa = Tier(arquitetura.model.quality_tier)
    escolhido = pick(candidatos, faixa)
    fallbacks = pick_fallback(candidatos, escolhido)

    razao = (
        f"Faixa '{faixa}' pedida pela arquitetura; "
        f"{len(candidatos)} de {len(disponiveis)} modelos atendem às capacidades "
        f"({', '.join(arquitetura.model.capability_needs) or 'nenhuma específica'})."
    )
    return escolhido, fallbacks, razao


class DiscoveryStep:
    name = StepName.DISCOVERY

    async def run(self, ctx: StepContext) -> StepOutcome:
        arquitetura = ArchitectureArtifact.model_validate(ctx.artifact(StepName.ARCHITECTURE))

        ferramentas, faltando = _match_tools(arquitetura.tools_needed)

        if arquitetura.knowledge.required:
            faltando.append(
                MissingResource(
                    type="knowledge_base",
                    need=arquitetura.knowledge.rationale,
                    reason=(
                        "Bases de conhecimento ainda não existem nesta versão da "
                        "plataforma. O agente será criado sem consulta a documentos."
                    ),
                )
            )

        modelo, fallbacks, razao = await _pick_model(ctx, arquitetura)

        artefato = DiscoveryArtifact(
            tools=ferramentas,
            missing=faltando,
            model_id=str(modelo.id),
            model_ref=modelo.model_ref,
            fallback_model_ids=[str(m.id) for m in fallbacks],
            selection_rationale=razao,
        )
        log.info(
            "recursos resolvidos",
            modelo=modelo.model_ref,
            ferramentas=[f.name for f in ferramentas],
            faltando=len(faltando),
        )
        return StepOutcome(artifact=artefato.model_dump(mode="json"))
