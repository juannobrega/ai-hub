"""Etapa 2 — Requirements Engineering.

Transforma a intenção em requisitos, pressupostos explícitos e lacunas.

A regra que mais importa: **não interromper por qualquer ausência**. Só vira
pergunta o que muda significativamente comportamento ou segurança; o resto
vira pressuposto registrado, com confiança — para que depois dê para auditar
o que foi decidido pela pessoa e o que foi inferido pelo sistema.
"""

import json
from typing import Any

from ai_hub.pipeline.baseline import apply_to, baseline_of
from ai_hub.pipeline.contracts import (
    Assumption,
    IntentArtifact,
    RequirementsArtifact,
    StepName,
)
from ai_hub.pipeline.llm import StepLLMError, structured_call
from ai_hub.pipeline.steps.base import StepBlockedError, StepContext, StepFailedError, StepOutcome

SYSTEM = """Você levanta requisitos para um agente de IA corporativo, a partir
de uma análise de intenção já feita.

Separe o que a pessoa pediu do que você está inferindo:
- `assumptions` é o que você decidiu por ela. Cada um precisa de justificativa
  e de uma confiança honesta — se você não tem base, a confiança é baixa.
- `open_questions` é o que você NÃO deve decidir sozinho.

Classifique cada lacuna:
- "critical": a resposta muda o comportamento ou a segurança de forma
  relevante, e seguir sem ela produziria o agente errado.
- "important": dá para seguir com um padrão, desde que ele fique transparente.
- "optional": resolva sozinho.

Seja econômico com "critical": perguntar demais trava a criação, e a maioria
das lacunas tem um padrão razoável. Em geral zero ou uma pergunta crítica.

Se o contexto já trouxer `respostas_do_usuario`, a rodada de perguntas já
aconteceu: incorpore as respostas e **não** marque nada como "critical" de
novo. O que ainda faltar vira pressuposto.

Escreva em português do Brasil."""


class RequirementsStep:
    name = StepName.REQUIREMENTS

    async def run(self, ctx: StepContext) -> StepOutcome:
        intent = IntentArtifact.model_validate(ctx.artifact(StepName.INTENT))

        contexto: dict[str, Any] = {
            "pedido_original": ctx.pipeline.description,
            "intencao": intent.model_dump(mode="json"),
        }
        if ctx.answers:
            contexto["respostas_do_usuario"] = ctx.answers
        base = baseline_of(ctx.pipeline)
        if base:
            contexto["agente_atual"] = base

        try:
            resultado = await structured_call(
                ctx.session,
                workspace_id=ctx.workspace_id,
                model=ctx.worker_model,
                output_type=RequirementsArtifact,
                system=apply_to(SYSTEM, ctx.pipeline),
                user=json.dumps(contexto, ensure_ascii=False, indent=2),
            )
        except StepLLMError as exc:
            raise StepFailedError(str(exc)) from exc

        requisitos = resultado.value
        criticas = [
            q
            for q in requisitos.open_questions
            if q.priority == "critical" and q.id not in ctx.answers
        ]

        if criticas and not ctx.answers:
            # Primeira e única rodada de perguntas. Fica em awaiting_input; ao
            # responder, a etapa roda de novo com as respostas no contexto.
            raise StepBlockedError([q.model_dump(mode="json") for q in criticas])

        if criticas:
            # Já perguntamos uma vez. Perguntar de novo a cada rodada vira
            # laço: o modelo sempre encontra mais uma dúvida razoável, e a
            # criação nunca termina. O que sobrou vira pressuposto explícito,
            # que é o que a especificação manda fazer com lacuna não crítica.
            for pergunta in criticas:
                requisitos.assumptions.append(
                    Assumption(
                        name=pergunta.id,
                        value="padrão da plataforma",
                        rationale=(
                            f"Pergunta não respondida nesta rodada: {pergunta.question} "
                            "Seguimos com o comportamento padrão; ajuste depois na "
                            "configuração do agente se necessário."
                        ),
                        confidence=0.4,
                    )
                )
            requisitos.open_questions = [
                q for q in requisitos.open_questions if q.priority != "critical"
            ]

        return StepOutcome(
            artifact=requisitos.model_dump(mode="json"),
            tokens_in=resultado.tokens_in,
            tokens_out=resultado.tokens_out,
            cost=resultado.cost,
            model_ref=resultado.model_ref,
        )
