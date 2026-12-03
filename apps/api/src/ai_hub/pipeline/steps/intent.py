"""Etapa 1 — Intent Analysis.

Converte a descrição em linguagem natural numa representação estruturada.
As etapas seguintes não devem depender de texto ambíguo.
"""

from ai_hub.domain.capabilities import vocabulary
from ai_hub.pipeline.baseline import apply_to, baseline_of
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
- Escreva em português do Brasil.

`required_capabilities`: escolha APENAS do vocabulário abaixo, e apenas o que
for indispensável para o agente cumprir o pedido.

{vocabulario}

A distinção que mais erra: **o assunto não é a capacidade**. Um agente que
escreve roteiros de vídeo produz texto — não exige `video_generation`. Um
agente que explica fotografia produz texto — não exige `image_generation`.
Só liste a capacidade quando o agente precisa de fato executar aquilo para
entregar o que foi pedido: gerar o vídeo, criar a imagem, transcrever o
áudio, buscar na internet, chamar o sistema externo.

Na dúvida entre "ele fala sobre" e "ele faz", não liste."""


class IntentStep:
    name = StepName.INTENT

    async def run(self, ctx: StepContext) -> StepOutcome:
        pedido = f"Pedido do usuário:\n\n{ctx.pipeline.description}"
        base = baseline_of(ctx.pipeline)
        if base:
            import json as _json

            pedido += "\n\nagente_atual:\n" + _json.dumps(base, ensure_ascii=False, indent=2)

        try:
            resultado = await structured_call(
                ctx.session,
                workspace_id=ctx.workspace_id,
                model=ctx.worker_model,
                output_type=IntentArtifact,
                system=apply_to(SYSTEM.format(vocabulario=vocabulary()), ctx.pipeline),
                user=pedido,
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
