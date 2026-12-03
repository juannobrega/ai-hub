"""Etapa 5 — Configuration Generation.

Monta a Agent Specification, o contrato entre o pipeline e o runtime.

Só o **prompt de sistema** é escrito pelo modelo. Todo o resto — modelo,
ferramentas, limites, formato — vem das etapas anteriores, que já
consultaram o catálogo real. Deixar o LLM montar a configuração inteira seria
convidá-lo a inventar ferramenta e modelo, que é justamente o que a etapa de
descoberta existe para impedir.
"""

import json

from pydantic import BaseModel, ConfigDict, Field

from ai_hub.pipeline.contracts import (
    AgentSpecification,
    ArchitectureArtifact,
    DiscoveryArtifact,
    IntentArtifact,
    RequirementsArtifact,
    SpecExecution,
    SpecIdentity,
    SpecInstructions,
    SpecMemory,
    SpecModel,
    SpecOutput,
    SpecTool,
    StepName,
)
from ai_hub.pipeline.llm import StepLLMError, structured_call
from ai_hub.pipeline.steps.base import StepContext, StepFailedError, StepOutcome


class _Instructions(BaseModel):
    """Só o que o modelo escreve. O resto é montado por código."""

    model_config = ConfigDict(extra="forbid")

    system: str = Field(description="Prompt de sistema completo, em português, pronto para uso.")
    behavior: list[str] = Field(description="Regras de comportamento, uma por item, no imperativo.")
    name: str = Field(description="Nome curto do agente, legível.")
    description: str = Field(
        description="Uma ou duas frases para o catálogo, dizendo o que ele faz."
    )


SYSTEM = """Você escreve o prompt de sistema de um agente de IA corporativo,
a partir do projeto técnico já decidido.

O prompt precisa:
- Dizer quem o agente é e qual o seu escopo, em uma ou duas frases.
- Instruir o que fazer quando a pergunta sai do escopo: dizer que não sabe, e
  não improvisar.
- Instruir sobre as ferramentas disponíveis, quando houver: diga **quando**
  usar cada uma, não só que existem. Modelos erram mais em "quando" do que em
  "como".
- Refletir as restrições levantadas nos requisitos.
- Ser direto. Prompt longo não é prompt melhor: cada instrução supérflua
  compete com as que importam.

Não invente ferramenta que não está na lista. Não prometa capacidade que o
agente não tem — em especial, não diga que ele consulta documentos se nenhuma
base foi associada.

Escreva em português do Brasil."""


class ConfigurationStep:
    name = StepName.CONFIGURATION

    async def run(self, ctx: StepContext) -> StepOutcome:
        intent = IntentArtifact.model_validate(ctx.artifact(StepName.INTENT))
        requisitos = RequirementsArtifact.model_validate(ctx.artifact(StepName.REQUIREMENTS))
        arquitetura = ArchitectureArtifact.model_validate(ctx.artifact(StepName.ARCHITECTURE))
        recursos = DiscoveryArtifact.model_validate(ctx.artifact(StepName.DISCOVERY))

        anterior = ctx.artifacts.get(str(StepName.OPTIMIZATION))
        orientacao = (
            "\n\nAjustes pedidos pela avaliação anterior:\n"
            + json.dumps(anterior, ensure_ascii=False)
            if anterior
            else ""
        )

        try:
            resultado = await structured_call(
                ctx.session,
                workspace_id=ctx.workspace_id,
                model=ctx.worker_model,
                output_type=_Instructions,
                system=SYSTEM,
                user=json.dumps(
                    {
                        "intencao": intent.model_dump(mode="json"),
                        "requisitos": requisitos.model_dump(mode="json"),
                        "arquitetura": arquitetura.model_dump(mode="json"),
                        "ferramentas_disponiveis": [
                            {"nome": t.name, "para": t.reason} for t in recursos.tools
                        ],
                        "recursos_indisponiveis": [
                            m.model_dump(mode="json") for m in recursos.missing
                        ],
                    },
                    ensure_ascii=False,
                    indent=2,
                )
                + orientacao,
            )
        except StepLLMError as exc:
            raise StepFailedError(str(exc)) from exc

        escrito = resultado.value

        spec = AgentSpecification(
            identity=SpecIdentity(
                name=escrito.name or intent.suggested_name,
                description=escrito.description or intent.description,
                category=intent.agent_type,
            ),
            instructions=SpecInstructions(system=escrito.system, behavior=escrito.behavior),
            model=SpecModel(
                model_id=recursos.model_id,
                model_ref=recursos.model_ref,
                fallback_model_ids=recursos.fallback_model_ids,
                parameters={
                    # Agente corporativo erra mais por criatividade excessiva do
                    # que por falta dela (ADR-0012).
                    "temperature": 0.2,
                    "max_tokens": 2048,
                },
            ),
            tools=[SpecTool(tool=t.name) for t in recursos.tools],
            memory=SpecMemory(
                enabled=arquitetura.memory.enabled,
                type=arquitetura.memory.type,
            ),
            output=SpecOutput(format=arquitetura.output_format),
            execution=SpecExecution(
                max_iterations=arquitetura.max_iterations,
                timeout_s=requisitos.non_functional.max_execution_time_s,
                max_cost_usd=0.50,
            ),
        )

        return StepOutcome(
            artifact=spec.model_dump(mode="json", by_alias=True),
            tokens_in=resultado.tokens_in,
            tokens_out=resultado.tokens_out,
            cost=resultado.cost,
            model_ref=resultado.model_ref,
        )
