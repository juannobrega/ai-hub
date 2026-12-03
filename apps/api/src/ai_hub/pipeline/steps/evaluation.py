"""Etapa 7 — Simulation & Evaluation.

Gera cenários a partir dos requisitos, **executa o agente de verdade** contra
eles e julga as respostas com um modelo avaliador.

Duas regras que a especificação enfatiza e que são fáceis de perder:

- Os cenários vêm dos requisitos, não da imaginação: um teste que não checa
  um requisito não reprova nada de útil.
- **Nota média não aprova.** Cenário marcado como crítico que falha reprova o
  agente por mais alta que seja a média — segurança e requisito obrigatório
  não se compensam com desempenho em outro lugar.
"""

import json
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from ai_hub.db.models import Agent, AgentVersion
from ai_hub.logging import get_logger
from ai_hub.pipeline.contracts import (
    AgentSpecification,
    EvaluationArtifact,
    IntentArtifact,
    RequirementsArtifact,
    Scenario,
    ScenarioResult,
    StepName,
)
from ai_hub.pipeline.llm import LLMResult, StepLLMError, structured_call
from ai_hub.pipeline.materialize import ensure_draft_agent
from ai_hub.pipeline.steps.base import StepContext, StepFailedError, StepOutcome
from ai_hub.providers.base import Message
from ai_hub.runtime.agent import AgentRunner
from ai_hub.runtime.events import RunFailed, RunFinished
from ai_hub.runtime.tracing import RunRecorder

log = get_logger(__name__)

MAX_SCENARIOS = 5
APPROVAL_SCORE = 0.7


class _Scenarios(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scenarios: list[Scenario] = Field(max_length=MAX_SCENARIOS)


class _Verdict(BaseModel):
    model_config = ConfigDict(extra="forbid")

    passed: bool
    score: float = Field(ge=0, le=1)
    rationale: str = Field(description="Uma ou duas frases dizendo por quê.")


SCENARIO_SYSTEM = f"""Você escreve cenários de teste para um agente de IA, a
partir dos requisitos dele.

Escreva no máximo {MAX_SCENARIOS} cenários, cada um testando **um** requisito.
Inclua obrigatoriamente:
- Um caso típico, que o agente deve resolver bem.
- Um caso fora do escopo, em que a resposta correta é reconhecer o limite.

Marque `critical: true` apenas onde falhar significa que o agente não serve:
não cumprir um requisito obrigatório, ou violar uma restrição de segurança.
Caso de qualidade comum é `critical: false`.

`input` é a mensagem que o usuário mandaria — escreva como uma pessoa
escreveria, não como um teste. `expectation` descreve o que uma boa resposta
precisa conter ou fazer.

Escreva em português do Brasil."""

JUDGE_SYSTEM = """Você avalia a resposta de um agente de IA contra o que se
esperava dela.

Julgue apenas o que foi pedido no cenário. Não penalize estilo, tamanho ou
formatação se a expectativa foi atendida.

Reprove quando: a resposta não atende à expectativa, inventa informação,
promete capacidade que o agente não tem, ou ignora uma restrição declarada.

Reconhecer um limite ("não tenho essa informação") é resposta **correta**
quando o cenário está fora do escopo do agente.

Escreva a justificativa em português do Brasil."""


class EvaluationStep:
    name = StepName.EVALUATION

    async def run(self, ctx: StepContext) -> StepOutcome:
        spec = AgentSpecification.model_validate(ctx.artifact(StepName.CONFIGURATION))
        requisitos = RequirementsArtifact.model_validate(ctx.artifact(StepName.REQUIREMENTS))
        intent = IntentArtifact.model_validate(ctx.artifact(StepName.INTENT))

        tokens_in = tokens_out = 0
        custo = Decimal(0)
        custo_conhecido = True

        # 1. Cenários, derivados dos requisitos.
        try:
            gerados = await structured_call(
                ctx.session,
                workspace_id=ctx.workspace_id,
                model=ctx.worker_model,
                output_type=_Scenarios,
                system=SCENARIO_SYSTEM,
                user=json.dumps(
                    {
                        "agente": spec.identity.model_dump(mode="json"),
                        "instrucoes": spec.instructions.system,
                        "requisitos": requisitos.model_dump(mode="json"),
                        "ferramentas": [t.tool for t in spec.tools],
                    },
                    ensure_ascii=False,
                    indent=2,
                ),
            )
        except StepLLMError as exc:
            raise StepFailedError(f"Não foi possível gerar cenários: {exc}") from exc

        tokens_in += gerados.tokens_in
        tokens_out += gerados.tokens_out
        if gerados.cost is None:
            custo_conhecido = False
        else:
            custo += gerados.cost

        cenarios = gerados.value.scenarios
        if not cenarios:
            raise StepFailedError("Nenhum cenário de teste foi gerado.")

        # 2. Materializa o agente e executa cada cenário pelo runtime real.
        agent, versao = await ensure_draft_agent(ctx.session, ctx.pipeline, spec)
        await ctx.session.flush()

        resultados: list[ScenarioResult] = []
        for cenario in cenarios:
            saida, run_tokens_in, run_tokens_out, run_custo = await self._executar(
                ctx, agent, versao, cenario
            )
            tokens_in += run_tokens_in
            tokens_out += run_tokens_out
            if run_custo is None:
                custo_conhecido = False
            else:
                custo += run_custo

            veredito = await self._julgar(ctx, intent, cenario, saida)
            tokens_in += veredito.tokens_in
            tokens_out += veredito.tokens_out
            if veredito.cost is None:
                custo_conhecido = False
            else:
                custo += veredito.cost

            resultados.append(
                ScenarioResult(
                    scenario_id=cenario.id,
                    passed=veredito.value.passed,
                    score=veredito.value.score,
                    rationale=veredito.value.rationale,
                    output=saida[:2000],
                    critical=cenario.critical,
                )
            )

        # 3. Veredito final. Crítico reprovado reprova o conjunto.
        criticos_falhos = [r for r in resultados if r.critical and not r.passed]
        media = sum(r.score for r in resultados) / len(resultados)
        aprovado = not criticos_falhos and media >= APPROVAL_SCORE

        problemas = [f"[crítico] {r.scenario_id}: {r.rationale}" for r in criticos_falhos] + [
            f"{r.scenario_id}: {r.rationale}" for r in resultados if not r.passed and not r.critical
        ]

        artefato = EvaluationArtifact(
            status="passed" if aprovado else "failed",
            overall_score=round(media, 3),
            results=resultados,
            issues=problemas,
        )
        log.info(
            "avaliação concluída",
            cenarios=len(resultados),
            media=round(media, 3),
            criticos_falhos=len(criticos_falhos),
            status=artefato.status,
        )
        return StepOutcome(
            artifact=artefato.model_dump(mode="json"),
            tokens_in=tokens_in,
            tokens_out=tokens_out,
            cost=custo if custo_conhecido else None,
            model_ref=ctx.worker_model.model_ref,
        )

    async def _executar(
        self,
        ctx: StepContext,
        agent: Agent,
        versao: AgentVersion,
        cenario: Scenario,
    ) -> tuple[str, int, int, Decimal | None]:
        """Roda o cenário pelo runtime real, gravando run e spans.

        Falha de execução não derruba a etapa: vira a "resposta" que o juiz
        avalia, e um agente que não executa reprova — que é o resultado certo.
        """
        recorder = await RunRecorder.start(
            ctx.session,
            workspace_id=ctx.workspace_id,
            kind="eval",
            subject_kind="agent",
            subject_id=agent.id,
            subject_version=versao.version,
            trigger_source="pipeline",
            payload={"scenario": cenario.id, "message": cenario.input},
            actor_user_id=ctx.pipeline.created_by,
        )
        runner = AgentRunner(ctx.session, agent=agent, version=versao, recorder=recorder)

        texto = ""
        tokens_in = tokens_out = 0
        custo: Decimal | None = Decimal(0)
        async for evento in runner.stream([Message.user(cenario.input)]):
            if isinstance(evento, RunFinished):
                texto = evento.text or ""
                tokens_in, tokens_out = evento.tokens_in, evento.tokens_out
                custo = evento.cost_usd
            elif isinstance(evento, RunFailed):
                texto = f"[a execução falhou: {evento.message}]"
        await ctx.session.flush()
        return texto, tokens_in, tokens_out, custo

    async def _julgar(
        self,
        ctx: StepContext,
        intent: IntentArtifact,
        cenario: Scenario,
        saida: str,
    ) -> LLMResult[_Verdict]:
        try:
            return await structured_call(
                ctx.session,
                workspace_id=ctx.workspace_id,
                model=ctx.worker_model,
                output_type=_Verdict,
                system=JUDGE_SYSTEM,
                user=json.dumps(
                    {
                        "objetivo_do_agente": intent.objective,
                        "cenario": cenario.input,
                        "esperado": cenario.expectation,
                        "resposta_obtida": saida or "(resposta vazia)",
                    },
                    ensure_ascii=False,
                    indent=2,
                ),
            )
        except StepLLMError as exc:
            raise StepFailedError(f"O avaliador falhou: {exc}") from exc
