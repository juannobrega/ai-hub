"""Tipos canônicos e protocolos da camada de provedores.

Estes tipos são a fronteira: o runtime fala só esta linguagem, e cada adapter
traduz de e para o formato nativo do seu fornecedor. Quando um recurso existe
só em um provedor (como o `cache_control` da Anthropic), ele entra como campo
opcional aqui e é ignorado pelos adapters que não o suportam — nunca como
vazamento do formato nativo para cima.
"""

from collections.abc import AsyncIterator, Sequence
from typing import Any, Literal, Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field

# ─── Conteúdo de mensagem ───────────────────────────────────────────────────


class TextBlock(BaseModel):
    type: Literal["text"] = "text"
    text: str


class ImageBlock(BaseModel):
    type: Literal["image"] = "image"
    media_type: str
    data: str
    """Conteúdo em base64. URL remota não é aceita: o Hub precisa poder
    reproduzir a chamada depois, e URL externa pode ter mudado."""


class ToolUseBlock(BaseModel):
    type: Literal["tool_use"] = "tool_use"
    id: str
    name: str
    input: dict[str, Any] = Field(default_factory=dict)


class ToolResultBlock(BaseModel):
    type: Literal["tool_result"] = "tool_result"
    tool_use_id: str
    content: str
    is_error: bool = False


ContentBlock = TextBlock | ImageBlock | ToolUseBlock | ToolResultBlock


class Message(BaseModel):
    role: Literal["user", "assistant"]
    content: list[ContentBlock]

    @classmethod
    def user(cls, text: str) -> "Message":
        return cls(role="user", content=[TextBlock(text=text)])

    @classmethod
    def assistant(cls, text: str) -> "Message":
        return cls(role="assistant", content=[TextBlock(text=text)])

    def text(self) -> str:
        return "".join(b.text for b in self.content if isinstance(b, TextBlock))


# ─── Ferramentas ────────────────────────────────────────────────────────────


class ToolSchema(BaseModel):
    name: str
    description: str
    input_schema: dict[str, Any]
    """JSON Schema neutro. Cada adapter o embrulha no formato do fornecedor."""


class ToolCall(BaseModel):
    id: str
    name: str
    arguments: dict[str, Any] = Field(default_factory=dict)


# ─── Request e response ─────────────────────────────────────────────────────


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    model_ref: str
    system: str | None = None
    messages: list[Message]
    tools: list[ToolSchema] = Field(default_factory=list)
    tool_choice: Literal["auto", "none", "required"] = "auto"
    max_tokens: int = Field(default=4096, ge=1)
    temperature: float | None = Field(default=None, ge=0, le=2)
    top_p: float | None = Field(default=None, gt=0, le=1)
    stop: list[str] = Field(default_factory=list)
    response_schema: dict[str, Any] | None = None
    """JSON Schema para saída estruturada, quando o modelo suportar."""
    cache_system: bool = False
    """Marca o prefixo de sistema como cacheável. Adapters sem cache ignoram."""
    metadata: dict[str, str] = Field(default_factory=dict)
    """Correlação: run_id, agent_id. Nunca dado sensível — alguns provedores
    registram este campo do lado deles."""


class Usage(BaseModel):
    tokens_in: int = 0
    tokens_out: int = 0
    cache_read: int = 0
    cache_write: int = 0
    provider_cost_usd: float | None = None
    """Custo informado pelo provedor, quando houver. Tem precedência sobre o
    cálculo a partir da tabela de preços."""


FinishReason = Literal["stop", "length", "tool_use", "content_filter", "error"]


class ChatResponse(BaseModel):
    text: str | None = None
    tool_calls: list[ToolCall] = Field(default_factory=list)
    finish_reason: FinishReason = "stop"
    usage: Usage = Field(default_factory=Usage)
    model_ref: str = ""
    provider: str = ""
    dropped_params: list[str] = Field(default_factory=list)
    """Parâmetros descartados pelo provedor. Vão para o span: ajuste que não
    chega ao modelo precisa ser visível, senão alguém procura por horas o
    efeito de uma temperatura que nunca foi aplicada."""
    raw: dict[str, Any] = Field(default_factory=dict)
    """Resposta bruta, gravada no span para depuração."""


# ─── Eventos de streaming ───────────────────────────────────────────────────
# O runtime consome APENAS estes eventos. A tradução a partir do formato nativo
# é responsabilidade do adapter, e a API os reemite como SSE.


class MessageStartEvent(BaseModel):
    type: Literal["message_start"] = "message_start"
    model_ref: str
    provider: str
    dropped_params: list[str] = Field(default_factory=list)
    """Parâmetros do pedido que este provedor não aceita e descartou.

    Viaja no evento, e não em atributo do cliente, porque o cliente é
    compartilhado entre requisições concorrentes — estado mutável ali vazaria
    o aviso de um pedido para o span de outro."""


class TextDeltaEvent(BaseModel):
    type: Literal["text_delta"] = "text_delta"
    text: str


class ToolCallStartEvent(BaseModel):
    type: Literal["tool_call_start"] = "tool_call_start"
    id: str
    name: str


class ToolCallDeltaEvent(BaseModel):
    type: Literal["tool_call_delta"] = "tool_call_delta"
    id: str
    partial_json: str


class ToolCallEndEvent(BaseModel):
    type: Literal["tool_call_end"] = "tool_call_end"
    id: str
    name: str
    arguments: dict[str, Any] = Field(default_factory=dict)


class UsageEvent(BaseModel):
    type: Literal["usage"] = "usage"
    usage: Usage


class MessageEndEvent(BaseModel):
    type: Literal["message_end"] = "message_end"
    finish_reason: FinishReason


class ErrorEvent(BaseModel):
    type: Literal["error"] = "error"
    kind: str
    message: str
    retryable: bool


ChatEvent = (
    MessageStartEvent
    | TextDeltaEvent
    | ToolCallStartEvent
    | ToolCallDeltaEvent
    | ToolCallEndEvent
    | UsageEvent
    | MessageEndEvent
    | ErrorEvent
)


# ─── Protocolos ─────────────────────────────────────────────────────────────


@runtime_checkable
class ChatProvider(Protocol):
    slug: str

    async def chat(self, request: ChatRequest) -> ChatResponse: ...

    def stream(self, request: ChatRequest) -> AsyncIterator[ChatEvent]: ...

    async def close(self) -> None: ...


@runtime_checkable
class EmbeddingProvider(Protocol):
    slug: str

    async def embed(
        self,
        texts: Sequence[str],
        *,
        model_ref: str,
        input_type: Literal["document", "query"] = "document",
    ) -> list[list[float]]: ...

    async def close(self) -> None: ...


@runtime_checkable
class RerankProvider(Protocol):
    slug: str

    async def rerank(
        self, query: str, documents: Sequence[str], *, model_ref: str, top_n: int
    ) -> list[tuple[int, float]]: ...


# ─── Utilidade compartilhada ────────────────────────────────────────────────


def collect_response(events: Sequence[ChatEvent]) -> ChatResponse:
    """Reconstrói a resposta a partir dos eventos.

    Existe para que `chat()` possa ser implementado sobre `stream()` e para que
    o teste de contrato verifique que as duas formas concordam — divergência
    entre elas é bug clássico de adapter.
    """
    text_parts: list[str] = []
    calls: dict[str, ToolCall] = {}
    usage = Usage()
    finish: FinishReason = "stop"
    model_ref = provider = ""
    dropped: list[str] = []

    for event in events:
        match event:
            case MessageStartEvent():
                model_ref, provider = event.model_ref, event.provider
                dropped = list(event.dropped_params)
            case TextDeltaEvent():
                text_parts.append(event.text)
            case ToolCallEndEvent():
                calls[event.id] = ToolCall(id=event.id, name=event.name, arguments=event.arguments)
            case UsageEvent():
                usage = event.usage
            case MessageEndEvent():
                finish = event.finish_reason
            case ErrorEvent():
                finish = "error"
            case _:
                pass

    return ChatResponse(
        text="".join(text_parts) or None,
        tool_calls=list(calls.values()),
        finish_reason=finish,
        usage=usage,
        model_ref=model_ref,
        provider=provider,
        dropped_params=dropped,
    )
