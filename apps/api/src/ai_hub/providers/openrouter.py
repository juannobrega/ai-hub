"""Adapter do OpenRouter (API compatível com OpenAI).

Serve para dois propósitos: porta de entrada para modelos de terceiros sem
abrir conta nova, e **caminho alternativo para o mesmo modelo** — que é o
fallback que de fato protege, porque indisponibilidade costuma ser do caminho,
não do modelo.

Diferenças em relação à Anthropic tratadas aqui:

- `system` é uma mensagem de papel próprio;
- resultado de ferramenta vai em mensagem de papel `tool`, uma por resultado;
- argumentos de ferramenta chegam como **string JSON**, não objeto;
- `usage` só vem no stream se pedirmos `stream_options.include_usage`;
- o OpenRouter devolve o **custo real** quando pedimos `usage.include`, e esse
  valor tem precedência sobre nosso cálculo por tabela de preços.

A mesma classe serve qualquer endpoint compatível com OpenAI: basta outro
`base_url` e outro slug.
"""

import json
from collections.abc import AsyncIterator
from typing import Any, cast

import httpx
import openai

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
)
from ai_hub.providers.errors import ProviderError, ProviderErrorKind

SLUG = "openrouter"
DEFAULT_BASE_URL = "https://openrouter.ai/api/v1"

_STATUS_MAP = {
    400: ProviderErrorKind.INVALID_REQUEST,
    401: ProviderErrorKind.AUTH_FAILED,
    402: ProviderErrorKind.AUTH_FAILED,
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
    "stop": "stop",
    "length": "length",
    "tool_calls": "tool_use",
    "function_call": "tool_use",
    "content_filter": "content_filter",
}


def _classify(exc: Exception, model_ref: str, slug: str) -> ProviderError:
    status = getattr(exc, "status_code", None)
    text = str(exc)
    kind = _STATUS_MAP.get(status or 0, ProviderErrorKind.UNKNOWN)

    lowered = text.lower()
    if kind is ProviderErrorKind.INVALID_REQUEST and (
        "context" in lowered or "too long" in lowered or "maximum context" in lowered
    ):
        kind = ProviderErrorKind.CONTEXT_LENGTH_EXCEEDED
    if isinstance(exc, openai.APITimeoutError):
        kind = ProviderErrorKind.TIMEOUT
    elif isinstance(exc, openai.APIConnectionError):
        kind = ProviderErrorKind.UPSTREAM_ERROR

    return ProviderError(kind, text[:500], provider=slug, model_ref=model_ref, status_code=status)


def _messages_to_native(messages: list[Message], system: str | None) -> list[dict[str, Any]]:
    native: list[dict[str, Any]] = []
    if system:
        native.append({"role": "system", "content": system})

    for message in messages:
        tool_results = [b for b in message.content if isinstance(b, ToolResultBlock)]
        tool_uses = [b for b in message.content if isinstance(b, ToolUseBlock)]
        parts: list[dict[str, Any]] = []
        for block in message.content:
            if isinstance(block, TextBlock):
                parts.append({"type": "text", "text": block.text})
            elif isinstance(block, ImageBlock):
                parts.append(
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:{block.media_type};base64,{block.data}"},
                    }
                )

        # Cada tool_result vira a sua própria mensagem de papel `tool`.
        if tool_results:
            for result in tool_results:
                native.append(
                    {
                        "role": "tool",
                        "tool_call_id": result.tool_use_id,
                        "content": result.content,
                    }
                )
            if parts:
                native.append({"role": message.role, "content": parts})
            continue

        entry: dict[str, Any] = {"role": message.role}
        if tool_uses:
            entry["content"] = parts or None
            entry["tool_calls"] = [
                {
                    "id": use.id,
                    "type": "function",
                    "function": {
                        "name": use.name,
                        "arguments": json.dumps(use.input, ensure_ascii=False),
                    },
                }
                for use in tool_uses
            ]
        else:
            # Texto simples como string: alguns endpoints compatíveis não
            # aceitam lista de partes em mensagem sem imagem.
            entry["content"] = (
                parts[0]["text"] if len(parts) == 1 and parts[0]["type"] == "text" else parts
            )
        native.append(entry)

    return native


class OpenAICompatibleProvider:
    """Adapter para qualquer API compatível com OpenAI."""

    def __init__(
        self,
        api_key: str,
        *,
        slug: str = SLUG,
        base_url: str = DEFAULT_BASE_URL,
        timeout_s: float = 120.0,
        extra_headers: dict[str, str] | None = None,
        request_cost: bool = True,
        http_client: Any | None = None,
    ) -> None:
        self.slug = slug
        self._request_cost = request_cost
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")
        self._timeout_s = timeout_s
        # Ver nota em AnthropicProvider: o SDK usa `httpx2`, não `httpx`.
        self._client = openai.AsyncOpenAI(
            api_key=api_key,
            base_url=base_url,
            timeout=timeout_s,
            max_retries=0,  # retry e fallback são nossos (ver adapter Anthropic)
            default_headers=extra_headers or {},
            http_client=http_client,
        )

    def _build_kwargs(self, request: ChatRequest, *, stream: bool) -> dict[str, Any]:
        kwargs: dict[str, Any] = {
            "model": request.model_ref,
            "messages": _messages_to_native(request.messages, request.system),
            "max_tokens": request.max_tokens,
            "stream": stream,
        }
        if request.temperature is not None:
            kwargs["temperature"] = request.temperature
        if request.top_p is not None:
            kwargs["top_p"] = request.top_p
        if request.stop:
            kwargs["stop"] = request.stop
        if request.tools:
            kwargs["tools"] = [
                {
                    "type": "function",
                    "function": {
                        "name": t.name,
                        "description": t.description,
                        "parameters": t.input_schema,
                    },
                }
                for t in request.tools
            ]
            kwargs["tool_choice"] = request.tool_choice
        if request.response_schema is not None:
            kwargs["response_format"] = {
                "type": "json_schema",
                "json_schema": {
                    "name": "resposta",
                    "schema": request.response_schema,
                    "strict": True,
                },
            }
        if stream:
            # Sem isto o stream não traz usage, e o custo do span ficaria vazio.
            kwargs["stream_options"] = {"include_usage": True}
        if self._request_cost:
            kwargs["extra_body"] = {"usage": {"include": True}}
        return kwargs

    # ─── Streaming ──────────────────────────────────────────────────────────

    async def _iter_events(self, request: ChatRequest) -> AsyncIterator[ChatEvent]:
        yield MessageStartEvent(model_ref=request.model_ref, provider=self.slug)

        usage = Usage()
        finish: str = "stop"
        # index → (id, nome, pedaços de argumento)
        calls: dict[int, tuple[str, str, list[str]]] = {}
        started: set[int] = set()

        try:
            stream = await self._client.chat.completions.create(
                **self._build_kwargs(request, stream=True)
            )
            async for chunk in stream:
                raw_usage = getattr(chunk, "usage", None)
                if raw_usage is not None:
                    usage.tokens_in = getattr(raw_usage, "prompt_tokens", 0) or 0
                    usage.tokens_out = getattr(raw_usage, "completion_tokens", 0) or 0
                    cost = getattr(raw_usage, "cost", None)
                    if cost is not None:
                        usage.provider_cost_usd = float(cost)

                if not chunk.choices:
                    continue
                choice = chunk.choices[0]

                if choice.finish_reason:
                    finish = _FINISH_MAP.get(choice.finish_reason, "stop")

                delta = choice.delta
                if delta is None:
                    continue
                if delta.content:
                    yield TextDeltaEvent(text=delta.content)

                for tool_delta in delta.tool_calls or []:
                    index = tool_delta.index
                    call_id, name, chunks = calls.get(index, ("", "", []))
                    if tool_delta.id:
                        call_id = tool_delta.id
                    fn = tool_delta.function
                    if fn is not None and fn.name:
                        name = fn.name
                    calls[index] = (call_id, name, chunks)

                    if index not in started and call_id and name:
                        started.add(index)
                        yield ToolCallStartEvent(id=call_id, name=name)

                    if fn is not None and fn.arguments:
                        chunks.append(fn.arguments)
                        if call_id:
                            yield ToolCallDeltaEvent(id=call_id, partial_json=fn.arguments)

        except openai.APIError as exc:
            raise _classify(exc, request.model_ref, self.slug) from exc
        except Exception as exc:
            raise _classify(exc, request.model_ref, self.slug) from exc

        for call_id, name, chunks in calls.values():
            if call_id:
                yield ToolCallEndEvent(id=call_id, name=name, arguments=_safe_json("".join(chunks)))

        yield UsageEvent(usage=usage)
        yield MessageEndEvent(finish_reason=cast(FinishReason, finish))

    def stream(self, request: ChatRequest) -> AsyncIterator[ChatEvent]:
        return self._iter_events(request)

    # ─── Chamada única ──────────────────────────────────────────────────────

    async def chat(self, request: ChatRequest) -> ChatResponse:
        try:
            completion = await self._client.chat.completions.create(
                **self._build_kwargs(request, stream=False)
            )
        except openai.APIError as exc:
            raise _classify(exc, request.model_ref, self.slug) from exc
        except Exception as exc:
            raise _classify(exc, request.model_ref, self.slug) from exc

        choice = completion.choices[0]
        tool_calls = [
            ToolCall(
                id=tc.id,
                name=tc.function.name,
                arguments=_safe_json(tc.function.arguments or ""),
            )
            for tc in (choice.message.tool_calls or [])
        ]

        usage = Usage()
        if completion.usage is not None:
            usage.tokens_in = completion.usage.prompt_tokens or 0
            usage.tokens_out = completion.usage.completion_tokens or 0
            cost = getattr(completion.usage, "cost", None)
            if cost is not None:
                usage.provider_cost_usd = float(cost)

        return ChatResponse(
            text=choice.message.content or None,
            tool_calls=tool_calls,
            finish_reason=cast(
                FinishReason, _FINISH_MAP.get(choice.finish_reason or "stop", "stop")
            ),
            usage=usage,
            model_ref=completion.model,
            provider=self.slug,
            raw=completion.model_dump(mode="json"),
        )

    async def health(self) -> str:
        """Valida a credencial sem gastar token.

        Atenção: no OpenRouter o `GET /models` é **público** — responde 200 com
        chave inválida e não serve de verificação. Usamos `GET /key`, que exige
        autenticação de verdade; em outros endpoints compatíveis caímos no
        `models.list`, que costuma exigir.
        """
        if self.slug == SLUG:
            try:
                async with httpx.AsyncClient(timeout=self._timeout_s) as client:
                    response = await client.get(
                        f"{self._base_url}/key",
                        headers={"Authorization": f"Bearer {self._api_key}"},
                    )
            except httpx.HTTPError as exc:
                raise ProviderError(
                    ProviderErrorKind.UPSTREAM_ERROR,
                    str(exc)[:300],
                    provider=self.slug,
                ) from exc
            if response.status_code in (401, 403):
                raise ProviderError(
                    ProviderErrorKind.AUTH_FAILED,
                    "Credencial rejeitada pelo OpenRouter.",
                    provider=self.slug,
                    status_code=response.status_code,
                )
            if response.status_code >= 400:
                raise ProviderError(
                    _STATUS_MAP.get(response.status_code, ProviderErrorKind.UNKNOWN),
                    f"HTTP {response.status_code}: {response.text[:200]}",
                    provider=self.slug,
                    status_code=response.status_code,
                )
            data = (response.json() or {}).get("data") or {}
            limit = data.get("limit")
            usage = data.get("usage")
            detalhe = "credencial aceita"
            if usage is not None:
                detalhe += f" · uso US$ {usage}"
            if limit is not None:
                detalhe += f" de US$ {limit}"
            return detalhe

        try:
            page = await self._client.models.list()
        except openai.APIError as exc:
            raise _classify(exc, "-", self.slug) from exc
        except Exception as exc:
            raise _classify(exc, "-", self.slug) from exc
        return f"{len(page.data)} modelo(s) visível(is)"

    async def close(self) -> None:
        await self._client.close()


class OpenRouterProvider(OpenAICompatibleProvider):
    """OpenRouter com os headers de atribuição que ele recomenda."""

    def __init__(
        self,
        api_key: str,
        *,
        base_url: str = DEFAULT_BASE_URL,
        timeout_s: float = 120.0,
        app_url: str | None = None,
        app_title: str = "AI Hub",
        http_client: Any | None = None,
    ) -> None:
        headers = {"X-Title": app_title}
        if app_url:
            headers["HTTP-Referer"] = app_url
        super().__init__(
            api_key,
            slug=SLUG,
            base_url=base_url,
            timeout_s=timeout_s,
            extra_headers=headers,
            http_client=http_client,
        )


OPENAI_SLUG = "openai"
OPENAI_BASE_URL = "https://api.openai.com/v1"


class OpenAIProvider(OpenAICompatibleProvider):
    """OpenAI pela própria API.

    Herda o adapter compatível porque é o mesmo protocolo — a diferença está
    no endereço padrão e na verificação de credencial. Aqui `GET /models`
    **exige** autenticação e devolve só o que a conta alcança, ao contrário
    do OpenRouter, onde o mesmo caminho é público e responde 200 com chave
    inválida (foi o que fez a primeira verificação de saúde passar com
    credencial errada).
    """

    def __init__(
        self,
        api_key: str,
        *,
        base_url: str = OPENAI_BASE_URL,
        timeout_s: float = 120.0,
        organization: str | None = None,
        project: str | None = None,
        http_client: Any | None = None,
    ) -> None:
        headers: dict[str, str] = {}
        # Contas com várias organizações ou projetos precisam dizer qual, ou
        # a cobrança cai no padrão e o rateio interno não fecha.
        if organization:
            headers["OpenAI-Organization"] = organization
        if project:
            headers["OpenAI-Project"] = project
        super().__init__(
            api_key,
            slug=OPENAI_SLUG,
            base_url=base_url,
            timeout_s=timeout_s,
            extra_headers=headers or None,
            http_client=http_client,
        )


def _safe_json(raw: str) -> dict[str, Any]:
    if not raw.strip():
        return {}
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        return {"__raw__": raw}
    return parsed if isinstance(parsed, dict) else {"__value__": parsed}


__all__ = [
    "DEFAULT_BASE_URL",
    "OPENAI_BASE_URL",
    "OpenAICompatibleProvider",
    "OpenAIProvider",
    "OpenRouterProvider",
]
