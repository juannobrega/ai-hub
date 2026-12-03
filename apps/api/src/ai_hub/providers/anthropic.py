"""Adapter da Anthropic.

Particularidades tratadas aqui, e só aqui:

- `system` é parâmetro separado, não uma mensagem de papel "system";
- `tool_result` viaja em mensagem de papel *user*, não num papel próprio;
- **prompt caching** por `cache_control`, que reduz custo e latência em agentes
  de instrução longa — é vantagem real do fornecedor e vale expor;
- saída estruturada tem parâmetro nativo em `output_config.format`;
- **`temperature` e `top_p` não existem mais.** A API 2.x os removeu. O
  adapter os ignora e registra o fato no span, em vez de fingir que foram
  aplicados — parâmetro silenciosamente descartado é a pior forma de
  divergência entre o que a tela mostra e o que o modelo recebeu.
"""

import json
from collections.abc import AsyncIterator
from typing import Any, cast

import anthropic

from ai_hub.providers.base import (
    ChatEvent,
    ChatRequest,
    ChatResponse,
    FinishReason,
    ImageBlock,
    Message,
    MessageEndEvent,
    MessageStartEvent,
    TextBlock,
    TextDeltaEvent,
    ToolCall,
    ToolCallDeltaEvent,
    ToolCallEndEvent,
    ToolCallStartEvent,
    ToolResultBlock,
    ToolUseBlock,
    Usage,
    UsageEvent,
    collect_response,
)
from ai_hub.providers.errors import ProviderError, ProviderErrorKind

SLUG = "anthropic"

# Parâmetros que a API 2.x deixou de aceitar. Ignorados com registro, nunca
# em silêncio.
UNSUPPORTED_PARAMS = ("temperature", "top_p")

_STATUS_MAP = {
    400: ProviderErrorKind.INVALID_REQUEST,
    401: ProviderErrorKind.AUTH_FAILED,
    403: ProviderErrorKind.AUTH_FAILED,
    404: ProviderErrorKind.MODEL_NOT_FOUND,
    408: ProviderErrorKind.TIMEOUT,
    413: ProviderErrorKind.CONTEXT_LENGTH_EXCEEDED,
    429: ProviderErrorKind.RATE_LIMITED,
    500: ProviderErrorKind.UPSTREAM_ERROR,
    502: ProviderErrorKind.UPSTREAM_ERROR,
    503: ProviderErrorKind.OVERLOADED,
    529: ProviderErrorKind.OVERLOADED,
}

_FINISH_MAP: dict[str, str] = {
    "end_turn": "stop",
    "stop_sequence": "stop",
    "max_tokens": "length",
    "tool_use": "tool_use",
    "refusal": "content_filter",
}


def _classify(exc: Exception, model_ref: str) -> ProviderError:
    status = getattr(exc, "status_code", None)
    text = str(exc)
    kind = _STATUS_MAP.get(status or 0, ProviderErrorKind.UNKNOWN)

    # O 400 serve para muita coisa; a mensagem distingue os casos que mudam a
    # decisão do runtime (compactar contexto vs. falhar de vez).
    lowered = text.lower()
    if kind is ProviderErrorKind.INVALID_REQUEST and (
        "context" in lowered or "too long" in lowered or "max_tokens" in lowered
    ):
        kind = ProviderErrorKind.CONTEXT_LENGTH_EXCEEDED
    if isinstance(exc, anthropic.APITimeoutError):
        kind = ProviderErrorKind.TIMEOUT
    elif isinstance(exc, anthropic.APIConnectionError):
        kind = ProviderErrorKind.UPSTREAM_ERROR

    retry_after = None
    headers = getattr(getattr(exc, "response", None), "headers", None)
    if headers is not None:
        raw = headers.get("retry-after")
        if raw:
            try:
                retry_after = float(raw)
            except ValueError:
                retry_after = None

    return ProviderError(
        kind,
        text[:500],
        provider=SLUG,
        model_ref=model_ref,
        status_code=status,
        retry_after_s=retry_after,
    )


def dropped_params(request: ChatRequest) -> list[str]:
    """Parâmetros do pedido que a API 2.x não aceita mais.

    Enviá-los levanta `TypeError` no SDK; descartá-los em silêncio esconderia
    do operador que a configuração dele não teve efeito. Por isso são
    calculados e emitidos no evento de início.
    """
    return [nome for nome in UNSUPPORTED_PARAMS if getattr(request, nome, None) is not None]


def _block_to_native(block: Any) -> dict[str, Any]:
    match block:
        case TextBlock():
            return {"type": "text", "text": block.text}
        case ImageBlock():
            return {
                "type": "image",
                "source": {
                    "type": "base64",
                    "media_type": block.media_type,
                    "data": block.data,
                },
            }
        case ToolUseBlock():
            return {
                "type": "tool_use",
                "id": block.id,
                "name": block.name,
                "input": block.input,
            }
        case ToolResultBlock():
            return {
                "type": "tool_result",
                "tool_use_id": block.tool_use_id,
                "content": block.content,
                "is_error": block.is_error,
            }
        case _:  # pragma: no cover - união fechada
            raise ValueError(f"bloco não suportado: {type(block)!r}")


def _messages_to_native(messages: list[Message]) -> list[dict[str, Any]]:
    return [{"role": m.role, "content": [_block_to_native(b) for b in m.content]} for m in messages]


# Palavras-chave de JSON Schema que a saída estruturada da Anthropic recusa.
# São restrições de *validação*, não de forma: dizem quantos itens uma lista
# pode ter, não que ela é uma lista. Enviá-las derruba a requisição inteira
# com 400 — foi o que aconteceu quando a cadeia de fallback fez a Anthropic
# atender uma etapa do pipeline que antes era da OpenRouter, e o schema
# trazia `maxItems` vindo de um `Field(max_length=...)` do Pydantic.
#
# Removê-las não afrouxa nada: a resposta é validada contra o modelo Pydantic
# depois de chegar, e é essa validação que é o contrato. O schema enviado ao
# provedor serve para guiar a geração, não para garanti-la.
_SCHEMA_UNSUPPORTED = frozenset(
    {
        "maxItems",
        "minItems",
        "uniqueItems",
        "maxLength",
        "minLength",
        "pattern",
        "minimum",
        "maximum",
        "exclusiveMinimum",
        "exclusiveMaximum",
        "multipleOf",
        "maxProperties",
        "minProperties",
        "format",
        "default",
        "examples",
    }
)


def sanitize_schema(node: object) -> object:
    """Copia o schema sem as palavras-chave que a Anthropic recusa.

    Recursiva porque a restrição pode estar em qualquer profundidade —
    `$defs`, `items`, `properties`, `anyOf`.
    """
    if isinstance(node, dict):
        return {
            chave: sanitize_schema(valor)
            for chave, valor in node.items()
            if chave not in _SCHEMA_UNSUPPORTED
        }
    if isinstance(node, list):
        return [sanitize_schema(item) for item in node]
    return node


class AnthropicProvider:
    slug = SLUG

    def __init__(
        self,
        api_key: str,
        *,
        base_url: str | None = None,
        timeout_s: float = 120.0,
        extra_headers: dict[str, str] | None = None,
        http_client: Any | None = None,
    ) -> None:
        self._extra_headers = extra_headers or {}
        # `http_client` existe para injetar transporte nos testes. O SDK usa
        # `httpx2` internamente — *não* `httpx` —, então bibliotecas de mock
        # que monkeypatcham o httpx não interceptam nada aqui. Injetar o
        # cliente é mais previsível, e de quebra permite configurar pool e
        # proxy em produção sem tocar no adapter.
        self._client = anthropic.AsyncAnthropic(
            api_key=api_key,
            base_url=base_url,
            timeout=timeout_s,
            # Retry e fallback são nossos: o SDK retentando por conta própria
            # esconderia tentativas do trace e falsearia a latência medida.
            max_retries=0,
            http_client=http_client,
        )

    # ─── Montagem do payload ────────────────────────────────────────────────

    def _build_kwargs(self, request: ChatRequest) -> dict[str, Any]:
        kwargs: dict[str, Any] = {
            "model": request.model_ref,
            "messages": _messages_to_native(request.messages),
            "max_tokens": request.max_tokens,
        }

        if request.system:
            system_block: dict[str, Any] = {"type": "text", "text": request.system}
            if request.cache_system:
                system_block["cache_control"] = {"type": "ephemeral"}
            kwargs["system"] = [system_block]

        if request.stop:
            kwargs["stop_sequences"] = request.stop
        if request.metadata.get("user_ref"):
            kwargs["metadata"] = {"user_id": request.metadata["user_ref"]}

        tools = [
            {
                "name": t.name,
                "description": t.description,
                "input_schema": t.input_schema,
            }
            for t in request.tools
        ]

        if request.response_schema is not None:
            # Saída estruturada nativa: a validação é do provedor, não de uma
            # instrução em prosa que o modelo pode ignorar.
            kwargs["output_config"] = {
                "format": {
                    "type": "json_schema",
                    "schema": sanitize_schema(request.response_schema),
                }
            }
        if tools and request.tool_choice != "none":
            kwargs["tool_choice"] = {
                "auto": {"type": "auto"},
                "required": {"type": "any"},
            }[request.tool_choice]

        # tool_choice "none": a Anthropic não tem esse modo, então
        # simplesmente não enviamos ferramentas.
        if tools and request.tool_choice != "none":
            kwargs["tools"] = tools

        if self._extra_headers:
            kwargs["extra_headers"] = self._extra_headers
        return kwargs

    # ─── Streaming ──────────────────────────────────────────────────────────

    async def _iter_events(self, request: ChatRequest) -> AsyncIterator[ChatEvent]:
        """Consome o stream de eventos **crus** do SDK.

        `messages.create(stream=True)` devolve só os eventos `Raw*`, que são
        uma união discriminada por `type` — o verificador de tipos estreita
        cada ramo e o código fica checável. O helper `messages.stream()`
        acrescenta eventos agregados e alarga a união a ponto de só restar
        acesso dinâmico, que não dá para verificar.
        """
        kwargs = self._build_kwargs(request)
        yield MessageStartEvent(
            model_ref=request.model_ref,
            provider=SLUG,
            dropped_params=dropped_params(request),
        )

        usage = Usage()
        finish: str = "stop"
        open_calls: dict[int, tuple[str, str]] = {}
        buffers: dict[int, list[str]] = {}

        try:
            stream = await self._client.messages.create(**kwargs, stream=True)
            async for event in stream:
                if event.type == "message_start":
                    raw_usage = event.message.usage
                    usage.tokens_in = raw_usage.input_tokens or 0
                    usage.cache_read = raw_usage.cache_read_input_tokens or 0
                    usage.cache_write = raw_usage.cache_creation_input_tokens or 0

                elif event.type == "content_block_start":
                    block = event.content_block
                    if block.type == "tool_use":
                        open_calls[event.index] = (block.id, block.name)
                        buffers[event.index] = []
                        yield ToolCallStartEvent(id=block.id, name=block.name)

                elif event.type == "content_block_delta":
                    delta = event.delta
                    if delta.type == "text_delta":
                        yield TextDeltaEvent(text=delta.text)
                    elif delta.type == "input_json_delta":
                        call = open_calls.get(event.index)
                        if call is not None:
                            buffers[event.index].append(delta.partial_json)
                            yield ToolCallDeltaEvent(id=call[0], partial_json=delta.partial_json)

                elif event.type == "content_block_stop":
                    call = open_calls.pop(event.index, None)
                    if call is not None:
                        raw = "".join(buffers.pop(event.index, []))
                        yield ToolCallEndEvent(id=call[0], name=call[1], arguments=_safe_json(raw))

                elif event.type == "message_delta":
                    if event.delta.stop_reason:
                        finish = _FINISH_MAP.get(event.delta.stop_reason, "stop")
                    usage.tokens_out = event.usage.output_tokens or 0

        except anthropic.APIError as exc:
            raise _classify(exc, request.model_ref) from exc
        except ProviderError:
            raise
        except Exception as exc:
            raise _classify(exc, request.model_ref) from exc

        yield UsageEvent(usage=usage)
        yield MessageEndEvent(finish_reason=cast(FinishReason, finish))

    def stream(self, request: ChatRequest) -> AsyncIterator[ChatEvent]:
        return self._iter_events(request)

    # ─── Chamada única ──────────────────────────────────────────────────────

    async def chat(self, request: ChatRequest) -> ChatResponse:
        kwargs = self._build_kwargs(request)
        try:
            message = await self._client.messages.create(**kwargs)
        except anthropic.APIError as exc:
            raise _classify(exc, request.model_ref) from exc
        except Exception as exc:
            raise _classify(exc, request.model_ref) from exc

        texts: list[str] = []
        calls: list[ToolCall] = []
        for block in message.content:
            btype = getattr(block, "type", "")
            if btype == "text":
                texts.append(block.text)
            elif btype == "tool_use":
                calls.append(
                    ToolCall(id=block.id, name=block.name, arguments=dict(block.input or {}))
                )

        u = message.usage
        return ChatResponse(
            text="".join(texts) or None,
            tool_calls=calls,
            finish_reason=cast(
                FinishReason, _FINISH_MAP.get(message.stop_reason or "end_turn", "stop")
            ),
            usage=Usage(
                tokens_in=u.input_tokens or 0,
                tokens_out=u.output_tokens or 0,
                cache_read=getattr(u, "cache_read_input_tokens", 0) or 0,
                cache_write=getattr(u, "cache_creation_input_tokens", 0) or 0,
            ),
            model_ref=message.model,
            provider=SLUG,
            dropped_params=dropped_params(request),
            raw=message.model_dump(mode="json"),
        )

    async def health(self) -> str:
        """Valida a credencial sem gastar token.

        `models.list` exige autenticação e não consome inferência — melhor que
        uma chamada de chat mínima, que custaria dinheiro a cada verificação.
        """
        try:
            page = await self._client.models.list(limit=1)
        except anthropic.APIError as exc:
            raise _classify(exc, "-") from exc
        except Exception as exc:
            raise _classify(exc, "-") from exc
        return f"{len(page.data)} modelo(s) visível(is)"

    async def close(self) -> None:
        await self._client.close()


def _safe_json(raw: str) -> dict[str, Any]:
    """Argumento de ferramenta pode chegar truncado se o stream foi cortado.

    Devolver o texto cru sob `__raw__` preserva a evidência no trace em vez de
    estourar e perder o que já veio.
    """
    if not raw.strip():
        return {}
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        return {"__raw__": raw}
    return parsed if isinstance(parsed, dict) else {"__value__": parsed}


__all__ = ["AnthropicProvider", "collect_response"]
