"""Etapa 8 — Optimization.

Só roda quando a avaliação reprovou. Produz orientações para a etapa de
configuração refazer o prompt, e o orquestrador volta para ela.

Três regras que a especificação impõe e que são o que separa otimização de
trapaça:

- **Não remover requisito** para melhorar a nota.
- **Não alterar permissão de segurança** sozinha.
- **Teto de tentativas**, senão o laço vira conta aberta.
"""

import json

from ai_hub.pipeline.contracts import (
    AgentSpecification,
    EvaluationArtifact,
    OptimizationArtifact,
    StepName,
)
from ai_hub.pipeline.llm import StepLLMError, structured_call
from ai_hub.pipeline.steps.base import StepContext, StepFailedError, StepOutcome

MAX_ROUNDS = 2

SYSTEM = """Você corrige a configuração de um agente de IA que reprovou nos
testes.

Você recebe a configuração atual, os cenários que falharam e a justificativa
de cada falha. Produza orientações concretas para reescrever as instruções do
agente.

Regras inegociáveis:
- Não remova um requisito para o agente passar. Se ele falhou porque não
  cumpre um requisito, a correção é cumpri-lo, não deixar de exigi-lo.
- Não afrouxe restrição de segurança.
- Não acrescente ferramenta ou capacidade que não existe.
- Ataque a causa, não o sintoma: "seja mais detalhado" raramente é a causa;
  "a instrução não diz o que fazer quando a pergunta sai do escopo" é.

Cada item de `changes` deve ser uma mudança específica e aplicável.

Escreva em português do Brasil."""


class OptimizationStep:
    name = StepName.OPTIMIZATION

    async def run(self, ctx: StepContext) -> StepOutcome:
        avaliacao = EvaluationArtifact.model_validate(ctx.artifact(StepName.EVALUATION))

        if avaliacao.status == "passed":
            return StepOutcome(
                artifact=OptimizationArtifact(
                    applied=False,
                    changes=[],
                    rationale="A avaliação passou; nada a corrigir.",
                ).model_dump(mode="json")
            )

        spec = AgentSpecification.model_validate(ctx.artifact(StepName.CONFIGURATION))
        falhas = [r.model_dump(mode="json") for r in avaliacao.results if not r.passed]

        try:
            resultado = await structured_call(
                ctx.session,
                workspace_id=ctx.workspace_id,
                model=ctx.worker_model,
                output_type=OptimizationArtifact,
                system=SYSTEM,
                user=json.dumps(
                    {
                        "instrucoes_atuais": spec.instructions.model_dump(mode="json"),
                        "ferramentas": [t.tool for t in spec.tools],
                        "nota": avaliacao.overall_score,
                        "cenarios_reprovados": falhas,
                    },
                    ensure_ascii=False,
                    indent=2,
                ),
            )
        except StepLLMError as exc:
            raise StepFailedError(str(exc)) from exc

        artefato = resultado.value
        artefato.applied = bool(artefato.changes)
        return StepOutcome(
            artifact=artefato.model_dump(mode="json"),
            tokens_in=resultado.tokens_in,
            tokens_out=resultado.tokens_out,
            cost=resultado.cost,
            model_ref=resultado.model_ref,
        )
