"""Laço de execução do agente.

O ciclo é: chama o modelo → se pediu ferramenta, executa e devolve o
resultado → chama de novo → até o modelo responder sem pedir nada, ou algum
teto ser atingido.

Decisões que valem destacar:

- **A cadeia de fallback é montada por execução**, começando pelo modelo
  primário do agente, seguida dos fallbacks próprios dele e, por último, da
  cadeia global dos provedores. O agente escolhe; o workspace protege.
- **Falha de ferramenta volta ao modelo como resultado**, não derruba o run.
  O agente costuma saber contornar, e abortar joga fora o trabalho feito.
- **O teto é verificado antes de cada chamada**, com o gasto acumulado: parar
  depois de estourar já gastou.
"""

import time
from collections.abc import AsyncIterator
from decimal import Decimal
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ai_hub.db.models import Agent, AgentVersion
from ai_hub.logging import get_logger
from ai_hub.providers.base import (
    ChatRequest,
    Message,
    TextBlock,
    TextDeltaEvent,
    ToolCall,
    ToolCallEndEvent,
    ToolResultBlock,
    ToolSchema,
    ToolUseBlock,
    collect_response,
)
from ai_hub.providers.errors import ProviderError
from ai_hub.providers.execution import (
    Candidate,
    ChainExhaustedError,
    execute_stream,
    resolve_chain,
)
from ai_hub.runtime.budget import Budget, LimitExceededError
from ai_hub.runtime.costs import compute_cost, total_cost
from ai_hub.runtime.events import (
    FallbackUsed,
    IterationStarted,
    RunEvent,
    RunFailed,
    RunFinished,
    RunStarted,
    TextDelta,
    ToolFinished,
    ToolStarted,
)
from ai_hub.runtime.tools import NativeTool, ToolError, resolve_tools
from ai_hub.runtime.tracing import RunRecorder

log = get_logger(__name__)

DEFAULT_MAX_TOKENS = 4096


class RuntimeParams(BaseModel):
    """Contrato do JSONB `agent_versions.params`.

    Campos desconhecidos são ignorados de propósito: uma versão antiga pode
    ter guardado um parâmetro que não existe mais, e isso não deve impedir o
    agente de executar.
    """

    model_config = ConfigDict(extra="ignore")

    temperature: float | None = None
    top_p: float | None = None
    max_tokens: int = DEFAULT_MAX_TOKENS
    stop: list[str] = Field(default_factory=list)


class RuntimeLimits(BaseModel):
    """Contrato do JSONB `agent_versions.limits` (ADR-0009).

    Os defaults existem para versão antiga que foi gravada antes de algum
    teto passar a ser obrigatório — nunca para permitir execução sem limite.
    """

    model_config = ConfigDict(extra="ignore")

    max_iterations: int = Field(default=8, ge=1, le=100)
    timeout_s: float = Field(default=60, gt=0, le=3600)
    max_cost_usd: float | None = Field(default=0.50, gt=0)


async def build_chain(
    session: AsyncSession, version: AgentVersion, workspace_id: UUID
) -> list[Candidate]:
    """Cadeia desta execução: primário do agente, seus fallbacks, e a global.

    A cadeia do workspace entra no fim como rede de segurança — nunca na
    frente da escolha de quem configurou o agente.
    """
    global_chain = await resolve_chain(session, workspace_id)
    por_modelo = {c.model.id: c for c in global_chain}

    preferidos: list[UUID] = [version.model_id, *version.fallback_model_ids]
    cadeia: list[Candidate] = []
    vistos: set[UUID] = set()

    for model_id in preferidos:
        if model_id in vistos:
            continue
        candidato = por_modelo.get(model_id)
        if candidato is None:
            # Modelo escolhido pelo agente mas fora da cadeia global: ainda
            # assim é o que ele pediu, então resolvemos sob demanda.
            from ai_hub.providers.registry import registry

            try:
                resolvido = await registry.resolve(session, model_id)
            except ProviderError as exc:
                log.warning(
                    "modelo do agente indisponível",
                    model_id=str(model_id),
                    motivo=exc.message[:140],
                )
                continue
            candidato = Candidate(
                position=0,
                provider_row=resolvido.provider_row,
                model=resolvido.model,
                client=resolvido.provider,
            )
        vistos.add(model_id)
        cadeia.append(candidato)

    for candidato in global_chain:
        if candidato.model.id not in vistos:
            vistos.add(candidato.model.id)
            cadeia.append(candidato)

    for posicao, candidato in enumerate(cadeia, start=1):
        candidato.position = posicao
    return cadeia


def _tool_schemas(tools: list[NativeTool]) -> list[ToolSchema]:
    return [t.schema for t in tools]


class AgentRunner:
    """Executa uma versão de agente, gravando o trace."""

    def __init__(
        self,
        session: AsyncSession,
        *,
        agent: Agent,
        version: AgentVersion,
        recorder: RunRecorder,
    ) -> None:
        self.session = session
        self.agent = agent
        self.version = version
        self.recorder = recorder

        limites = RuntimeLimits.model_validate(version.limits or {})
        self.budget = Budget(
            max_iterations=limites.max_iterations,
            timeout_s=limites.timeout_s,
            max_cost_usd=(
                Decimal(str(limites.max_cost_usd)) if limites.max_cost_usd is not None else None
            ),
        )
        self.tools = resolve_tools(
            [str(b.get("tool")) for b in version.tool_bindings if b.get("tool")]
        )

    # ─── Ferramentas ────────────────────────────────────────────────────────

    async def _run_tool(self, call: ToolCall) -> tuple[str, bool, int]:
        tool = next((t for t in self.tools if t.schema.name == call.name), None)
        iniciou = time.monotonic()

        async with self.recorder.span(
            "tool", call.name, attributes={"tool_call_id": call.id}
        ) as span:
            span.set_input(call.arguments)
            if tool is None:
                # O modelo inventou uma ferramenta. Dizer isso a ele costuma
                # bastar para que corrija na iteração seguinte.
                mensagem = (
                    f"Ferramenta '{call.name}' não existe. Disponíveis: "
                    f"{', '.join(t.schema.name for t in self.tools) or 'nenhuma'}."
                )
                span.finish(status="error", output={"erro": mensagem})
                return mensagem, True, int((time.monotonic() - iniciou) * 1000)

            try:
                resultado = await tool.run(call.arguments)
            except ToolError as exc:
                span.finish(status="error", output={"erro": str(exc)})
                return str(exc), True, int((time.monotonic() - iniciou) * 1000)
            except Exception as exc:
                log.exception("ferramenta falhou", ferramenta=call.name)
                mensagem = f"A ferramenta falhou: {type(exc).__name__}: {exc}"
                span.finish(status="error", output={"erro": mensagem})
                return mensagem, True, int((time.monotonic() - iniciou) * 1000)

            span.finish(output={"resultado": resultado[:4000]})
            return resultado, False, int((time.monotonic() - iniciou) * 1000)

    # ─── Laço ───────────────────────────────────────────────────────────────

    async def stream(self, messages: list[Message]) -> AsyncIterator[RunEvent]:
        version = self.version
        chain = await build_chain(self.session, version, self.agent.workspace_id)
        if not chain:
            yield RunFailed(
                run_id=self.recorder.run.id,
                kind="no_model",
                message=(
                    "Nenhum modelo disponível. Verifique se o provedor está ativo "
                    "e com chave configurada em Configurações → Provedores."
                ),
            )
            await self.recorder.finish(
                status="failed",
                error={"kind": "no_model", "message": "cadeia vazia"},
                cost=Decimal(0),
            )
            return

        # O JSONB passa por schema antes de virar parâmetro de chamada: campo
        # solto num dict é onde erro de tipo se esconde até a produção.
        ajustes = RuntimeParams.model_validate(version.params or {})
        historico = list(messages)
        texto_final: list[str] = []
        tokens_in = tokens_out = 0
        usou_fallback = False
        modelo_anterior = chain[0].model.model_ref

        yield RunStarted(
            run_id=self.recorder.run.id,
            agent_slug=self.agent.slug,
            version=version.version,
            model_ref=chain[0].model.model_ref,
            provider=chain[0].provider_row.slug,
        )

        try:
            while True:
                self.budget.check_before_call()
                iteracao = self.budget.iterations + 1
                yield IterationStarted(iteration=iteracao, model_ref=modelo_anterior)

                def build(candidate: Candidate) -> ChatRequest:
                    limite = candidate.model.max_output_tokens or DEFAULT_MAX_TOKENS
                    return ChatRequest(
                        model_ref=candidate.model.model_ref,
                        system=version.system_prompt,
                        messages=historico,
                        tools=_tool_schemas(self.tools),
                        max_tokens=min(ajustes.max_tokens, limite),
                        temperature=ajustes.temperature,
                        top_p=ajustes.top_p,
                        stop=ajustes.stop,
                        response_schema=version.output_schema,
                        cache_system=True,
                        metadata={"run_id": str(self.recorder.run.id)},
                    )

                eventos: list[Any] = []
                usado: Candidate | None = None
                tentativas: list[Any] = []
                async with self.recorder.span(
                    "llm", f"iteração {iteracao}", attributes={"iteration": iteracao}
                ) as span:
                    span.set_input(
                        {
                            "system": version.system_prompt,
                            "messages": [m.model_dump(mode="json") for m in historico],
                            "tools": [t.name for t in _tool_schemas(self.tools)],
                        }
                    )

                    async for evento in execute_stream(chain, build, on_attempt=tentativas.append):
                        eventos.append(evento)
                        if isinstance(evento, TextDeltaEvent):
                            texto_final.append(evento.text)
                            yield TextDelta(text=evento.text)
                        elif isinstance(evento, ToolCallEndEvent):
                            yield ToolStarted(
                                id=evento.id, name=evento.name, arguments=evento.arguments
                            )

                    resposta = collect_response(eventos)
                    usado = next(
                        (c for c in chain if c.model.model_ref == resposta.model_ref),
                        chain[0],
                    )
                    custo = compute_cost(usado.model, resposta.usage)
                    tokens_in += resposta.usage.tokens_in
                    tokens_out += resposta.usage.tokens_out
                    self.budget.record_call(custo)

                    # As tentativas que falharam entram no span. Sem isto o
                    # fallback é invisível, e provedor primário fora do ar
                    # passa semanas sem ninguém notar — foi exatamente o que
                    # aconteceu quando o adapter da Anthropic quebrou.
                    falhas = [
                        {
                            "candidato": t.candidate_label,
                            "tentativa": t.attempt,
                            "erro": t.error_kind,
                            "mensagem": t.error_message,
                            "retentavel": t.retryable,
                            "duracao_ms": t.duration_ms,
                        }
                        for t in tentativas
                        if not t.succeeded
                    ]
                    atributos: dict[str, Any] = {
                        "provider": usado.provider_row.slug,
                        "model": resposta.model_ref,
                        "finish_reason": resposta.finish_reason,
                        "cache_read": resposta.usage.cache_read,
                    }
                    if falhas:
                        atributos["tentativas_falhas"] = falhas
                        atributos["modelo_pedido"] = chain[0].model.model_ref
                    if resposta.dropped_params:
                        # Parâmetro que o provedor não aceita mais. Fica no
                        # trace para que ninguém procure efeito de um ajuste
                        # que nunca chegou ao modelo.
                        atributos["parametros_ignorados"] = resposta.dropped_params

                    span.finish(
                        output={
                            "text": resposta.text,
                            "tool_calls": [c.model_dump(mode="json") for c in resposta.tool_calls],
                        },
                        attributes=atributos,
                        tokens_in=resposta.usage.tokens_in,
                        tokens_out=resposta.usage.tokens_out,
                        cost=custo,
                    )

                if usado is not None and usado.model.model_ref != modelo_anterior:
                    usou_fallback = True
                    ultima_falha = next((t for t in reversed(tentativas) if not t.succeeded), None)
                    yield FallbackUsed(
                        from_model=modelo_anterior,
                        to_model=usado.model.model_ref,
                        reason=(
                            f"{ultima_falha.error_kind}: {ultima_falha.error_message}"
                            if ultima_falha
                            else "o candidato anterior falhou"
                        ),
                    )
                    modelo_anterior = usado.model.model_ref

                if not resposta.tool_calls:
                    break

                # O turno do assistente precisa ir ao histórico com as chamadas
                # que ele fez, senão o próximo turno não tem a que responder.
                blocos: list[Any] = []
                if resposta.text:
                    blocos.append(TextBlock(text=resposta.text))
                blocos += [
                    ToolUseBlock(id=c.id, name=c.name, input=c.arguments)
                    for c in resposta.tool_calls
                ]
                historico.append(Message(role="assistant", content=blocos))

                resultados: list[Any] = []
                for chamada in resposta.tool_calls:
                    saida, falhou, duracao = await self._run_tool(chamada)
                    yield ToolFinished(
                        id=chamada.id,
                        name=chamada.name,
                        status="error" if falhou else "ok",
                        result=saida[:2000],
                        duration_ms=duracao,
                    )
                    resultados.append(
                        ToolResultBlock(
                            tool_use_id=chamada.id, content=saida[:8000], is_error=falhou
                        )
                    )
                historico.append(Message(role="user", content=resultados))

        except LimitExceededError as exc:
            await self._fail(
                kind=str(exc.kind),
                message=str(exc),
                texto=texto_final,
                tokens_in=tokens_in,
                tokens_out=tokens_out,
                usou_fallback=usou_fallback,
            )
            yield RunFailed(
                run_id=self.recorder.run.id,
                kind=str(exc.kind),
                message=str(exc),
                partial_text="".join(texto_final) or None,
            )
            return
        except ChainExhaustedError as exc:
            await self._fail(
                kind="chain_exhausted",
                message=str(exc),
                texto=texto_final,
                tokens_in=tokens_in,
                tokens_out=tokens_out,
                usou_fallback=usou_fallback,
            )
            yield RunFailed(
                run_id=self.recorder.run.id,
                kind="chain_exhausted",
                message=str(exc),
                partial_text="".join(texto_final) or None,
            )
            return

        texto = "".join(texto_final) or None
        custo_total = total_cost(self.recorder.costs)
        run = await self.recorder.finish(
            status="succeeded",
            output={"text": texto},
            tokens_in=tokens_in,
            tokens_out=tokens_out,
            cost=custo_total,
            iterations=self.budget.iterations,
            used_fallback=usou_fallback,
        )
        yield RunFinished(
            run_id=run.id,
            status="succeeded",
            text=texto,
            tokens_in=tokens_in,
            tokens_out=tokens_out,
            cost_usd=custo_total,
            iterations=self.budget.iterations,
            duration_ms=run.duration_ms or 0,
            used_fallback=usou_fallback,
        )

    async def _fail(
        self,
        *,
        kind: str,
        message: str,
        texto: list[str],
        tokens_in: int,
        tokens_out: int,
        usou_fallback: bool,
    ) -> None:
        await self.recorder.finish(
            status="failed",
            output={"partial_text": "".join(texto) or None},
            error={"kind": kind, "message": message},
            tokens_in=tokens_in,
            tokens_out=tokens_out,
            cost=total_cost(self.recorder.costs),
            iterations=self.budget.iterations,
            used_fallback=usou_fallback,
        )


async def load_version(
    session: AsyncSession, agent: Agent, *, version: int | None = None
) -> AgentVersion | None:
    """Carrega a versão pedida, a publicada, ou o rascunho — nessa ordem."""
    if version is not None:
        return (
            await session.execute(
                select(AgentVersion).where(
                    AgentVersion.agent_id == agent.id, AgentVersion.version == version
                )
            )
        ).scalar_one_or_none()
    alvo = agent.current_version_id or agent.draft_version_id
    return await session.get(AgentVersion, alvo) if alvo else None
