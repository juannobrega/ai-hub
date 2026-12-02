"""Etapa 1 — Intent Analysis.

Converte a descrição em linguagem natural numa representação estruturada.
As etapas seguintes não devem depender de texto ambíguo.
"""

from ai_hub.pipeline.contracts import IntentArtifact, StepName
from ai_hub.pipeline.llm import StepLLMError, structured_call
from ai_hub.pipeline.steps.base import StepContext, StepFailedError, StepOutcome

SYSTEM = """Você analisa pedidos de criação de agentes de IA numa plataforma
corporativa. Sua tarefa é entender o que a pessoa quer, não projetar a solução.

Regras:
- Não escolha ferramentas nem modelos específicos. Isso é de outra etapa.
- Não invente capacidades que o pedido não sugere.
- Preserve a intenção original: se o pedido é vago, reflita a vagueza em vez
  de preencher com suposições ambiciosas.
- `complexity` é "low" para responder/classificar, "medium" quando precisa
  consultar ou calcular, "high" quando envolve várias fontes e decisões.
- Escreva em português do Brasil."""


class IntentStep:
    name = StepName.INTENT

    async def run(self, ctx: StepContext) -> StepOutcome:
        try:
            resultado = await structured_call(
                ctx.session,
                model=ctx.worker_model,
                output_type=IntentArtifact,
                system=SYSTEM,
                user=f"Pedido do usuário:\n\n{ctx.pipeline.description}",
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
