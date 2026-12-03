"""Etapa 3 — Agent Architecture Design.

Transforma requisitos em decisões arquiteturais, escolhendo **a arquitetura
mais simples que atende**. A especificação é explícita: multiagente não deve
ser escolhido só porque o problema parece complexo — e aqui nem é uma opção,
porque workflows ficaram para depois (ADR-0030).

O modelo não é escolhido por nome nesta etapa: ela declara as **capacidades
necessárias**, e a etapa de descoberta casa isso com o catálogo real. Pedir
um nome de modelo ao LLM convida à alucinação de modelos que não existem.
"""

import json

from ai_hub.pipeline.contracts import (
    ArchitectureArtifact,
    IntentArtifact,
    RequirementsArtifact,
    StepName,
)
from ai_hub.pipeline.llm import StepLLMError, structured_call
from ai_hub.pipeline.steps.base import StepContext, StepFailedError, StepOutcome

SYSTEM = """Você projeta a arquitetura de um agente de IA corporativo.

Escolha sempre a arquitetura **mais simples** que atenda aos requisitos.
Capacidade a mais é custo e superfície de falha a mais.

Sobre o modelo: não escolha um modelo pelo nome. Declare apenas as
capacidades necessárias em `capability_needs`, e outra etapa casa isso com o
catálogo real da plataforma. Inclua "tools" só se o agente realmente precisar
chamar algo; "long_context" só se for lidar com textos longos de verdade.

Sobre ferramentas: descreva a **função** necessária em linguagem comum, não
um nome de produto. Exemplos: "saber a data de hoje", "fazer contas",
"consultar um sistema externo".

Sobre memória: "conversation" basta para manter o fio de uma conversa.
Só peça "persistent" se o agente precisar lembrar entre sessões diferentes.

`max_iterations` é quantas rodadas de ferramenta o agente pode fazer antes de
responder. Três a seis cobre quase tudo.

Escreva em português do Brasil."""


class ArchitectureStep:
    name = StepName.ARCHITECTURE

    async def run(self, ctx: StepContext) -> StepOutcome:
        intent = IntentArtifact.model_validate(ctx.artifact(StepName.INTENT))
        requisitos = RequirementsArtifact.model_validate(ctx.artifact(StepName.REQUIREMENTS))

        try:
            resultado = await structured_call(
                ctx.session,
                workspace_id=ctx.workspace_id,
                model=ctx.worker_model,
                output_type=ArchitectureArtifact,
                system=SYSTEM,
                user=json.dumps(
                    {
                        "intencao": intent.model_dump(mode="json"),
                        "requisitos": requisitos.model_dump(mode="json"),
                        "restricoes_da_plataforma": [
                            "Bases de conhecimento ainda não existem nesta versão.",
                            "Multiagente ainda não existe: use single_agent.",
                        ],
                    },
                    ensure_ascii=False,
                    indent=2,
                ),
            )
        except StepLLMError as exc:
            raise StepFailedError(str(exc)) from exc

        return StepOutcome(
            artifact=resultado.value.model_dump(mode="json"),
            tokens_in=resultado.tokens_in,
            tokens_out=resultado.tokens_out,
            cost=resultado.cost,
            model_ref=resultado.model_ref,
        )
