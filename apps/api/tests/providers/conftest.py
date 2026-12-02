"""Fábricas de payload por fornecedor.

Cada adapter precisa de respostas no formato nativo do seu fornecedor. Isolar
essa construção aqui é o que permite a suíte de contrato rodar os **mesmos
casos** contra todos os adapters — que é o critério de aceite da ADR-0003.

**Por que não usamos respx:** os SDKs da Anthropic e da OpenAI passaram a usar
`httpx2`, não `httpx`. Bibliotecas de mock que monkeypatcham o `httpx`
simplesmente não interceptam — e, pior, não falham: a chamada vai para a
internet de verdade, e o teste "passa" ou falha por motivo errado. Aqui
injetamos um `httpx2.MockTransport` explícito, que é determinístico e não
depende de monkeypatch.
"""

import json
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import httpx2
import pytest

from ai_hub.providers.anthropic import AnthropicProvider
from ai_hub.providers.base import ChatProvider
from ai_hub.providers.openrouter import OpenRouterProvider

Responder = Callable[[httpx2.Request], httpx2.Response]


def mock_client(responder: Responder) -> httpx2.AsyncClient:
    """Cliente HTTP que responde do handler, sem tocar a rede."""
    return httpx2.AsyncClient(transport=httpx2.MockTransport(responder))


def json_responder(payload: dict[str, Any], status: int = 200) -> Responder:
    return lambda _request: httpx2.Response(status, json=payload)


def sse_responder(body: str, status: int = 200) -> Responder:
    return lambda _request: httpx2.Response(
        status, text=body, headers={"content-type": "text/event-stream"}
    )


def error_responder(status: int, payload: dict[str, Any]) -> Responder:
    return lambda _request: httpx2.Response(status, json=payload)


def raising_responder(exc: Exception) -> Responder:
    def _raise(_request: httpx2.Request) -> httpx2.Response:
        raise exc

    return _raise


def sequence_responder(responders: list[Responder]) -> Responder:
    """Respostas em ordem, para comparar `chat()` com `stream()`."""
    state = {"i": 0}

    def _next(request: httpx2.Request) -> httpx2.Response:
        index = min(state["i"], len(responders) - 1)
        state["i"] += 1
        return responders[index](request)

    return _next


def _sse(events: list[tuple[str | None, dict[str, Any] | str]]) -> str:
    out = []
    for name, data in events:
        if name:
            out.append(f"event: {name}")
        body = data if isinstance(data, str) else json.dumps(data)
        out.append(f"data: {body}\n")
    return "\n".join(out)


# ─── Anthropic ──────────────────────────────────────────────────────────────

_ANTHROPIC_MSG = {
    "id": "msg_01",
    "type": "message",
    "role": "assistant",
    "model": "claude-sonnet-5",
    "stop_reason": "end_turn",
    "stop_sequence": None,
    "usage": {"input_tokens": 120, "output_tokens": 18},
}


def _anthropic_text() -> dict[str, Any]:
    return {**_ANTHROPIC_MSG, "content": [{"type": "text", "text": "Olá, mundo."}]}


def _anthropic_tool() -> dict[str, Any]:
    return {
        **_ANTHROPIC_MSG,
        "stop_reason": "tool_use",
        "content": [
            {"type": "text", "text": "Vou consultar."},
            {
                "type": "tool_use",
                "id": "toolu_1",
                "name": "buscar_pedido",
                "input": {"pedido_id": "A-123"},
            },
        ],
    }


def _anthropic_text_stream() -> str:
    return _sse(
        [
            (
                "message_start",
                {"type": "message_start", "message": {**_ANTHROPIC_MSG, "content": []}},
            ),
            (
                "content_block_start",
                {
                    "type": "content_block_start",
                    "index": 0,
                    "content_block": {"type": "text", "text": ""},
                },
            ),
            (
                "content_block_delta",
                {
                    "type": "content_block_delta",
                    "index": 0,
                    "delta": {"type": "text_delta", "text": "Olá, "},
                },
            ),
            (
                "content_block_delta",
                {
                    "type": "content_block_delta",
                    "index": 0,
                    "delta": {"type": "text_delta", "text": "mundo."},
                },
            ),
            ("content_block_stop", {"type": "content_block_stop", "index": 0}),
            (
                "message_delta",
                {
                    "type": "message_delta",
                    "delta": {"stop_reason": "end_turn", "stop_sequence": None},
                    "usage": {"output_tokens": 18},
                },
            ),
            ("message_stop", {"type": "message_stop"}),
        ]
    )


def _anthropic_tool_stream() -> str:
    return _sse(
        [
            (
                "message_start",
                {"type": "message_start", "message": {**_ANTHROPIC_MSG, "content": []}},
            ),
            (
                "content_block_start",
                {
                    "type": "content_block_start",
                    "index": 0,
                    "content_block": {
                        "type": "tool_use",
                        "id": "toolu_1",
                        "name": "buscar_pedido",
                        "input": {},
                    },
                },
            ),
            (
                "content_block_delta",
                {
                    "type": "content_block_delta",
                    "index": 0,
                    "delta": {"type": "input_json_delta", "partial_json": '{"pedido_id"'},
                },
            ),
            (
                "content_block_delta",
                {
                    "type": "content_block_delta",
                    "index": 0,
                    "delta": {"type": "input_json_delta", "partial_json": ': "A-123"}'},
                },
            ),
            ("content_block_stop", {"type": "content_block_stop", "index": 0}),
            (
                "message_delta",
                {
                    "type": "message_delta",
                    "delta": {"stop_reason": "tool_use"},
                    "usage": {"output_tokens": 18},
                },
            ),
            ("message_stop", {"type": "message_stop"}),
        ]
    )


# ─── OpenAI-compatível (OpenRouter) ─────────────────────────────────────────

_USAGE = {"prompt_tokens": 120, "completion_tokens": 18, "total_tokens": 138}


def _openai_text() -> dict[str, Any]:
    return {
        "id": "chatcmpl-1",
        "object": "chat.completion",
        "created": 1,
        "model": "anthropic/claude-sonnet-5",
        "choices": [
            {
                "index": 0,
                "message": {"role": "assistant", "content": "Olá, mundo."},
                "finish_reason": "stop",
            }
        ],
        "usage": _USAGE,
    }


def _openai_tool() -> dict[str, Any]:
    return {
        "id": "chatcmpl-2",
        "object": "chat.completion",
        "created": 1,
        "model": "anthropic/claude-sonnet-5",
        "choices": [
            {
                "index": 0,
                "message": {
                    "role": "assistant",
                    "content": "Vou consultar.",
                    "tool_calls": [
                        {
                            "id": "toolu_1",
                            "type": "function",
                            "function": {
                                "name": "buscar_pedido",
                                "arguments": '{"pedido_id": "A-123"}',
                            },
                        }
                    ],
                },
                "finish_reason": "tool_calls",
            }
        ],
        "usage": _USAGE,
    }


def _chunk(**choice: Any) -> dict[str, Any]:
    return {
        "id": "chatcmpl-1",
        "object": "chat.completion.chunk",
        "created": 1,
        "model": "anthropic/claude-sonnet-5",
        "choices": [{"index": 0, "finish_reason": None, **choice}],
    }


def _openai_text_stream() -> str:
    return _sse(
        [
            (None, _chunk(delta={"role": "assistant", "content": "Olá, "})),
            (None, _chunk(delta={"content": "mundo."})),
            (None, _chunk(delta={}, finish_reason="stop")),
            (
                None,
                {
                    "id": "chatcmpl-1",
                    "object": "chat.completion.chunk",
                    "created": 1,
                    "model": "anthropic/claude-sonnet-5",
                    "choices": [],
                    "usage": _USAGE,
                },
            ),
            (None, "[DONE]"),
        ]
    )


def _openai_tool_stream() -> str:
    return _sse(
        [
            (
                None,
                _chunk(
                    delta={
                        "role": "assistant",
                        "tool_calls": [
                            {
                                "index": 0,
                                "id": "toolu_1",
                                "type": "function",
                                "function": {"name": "buscar_pedido", "arguments": ""},
                            }
                        ],
                    }
                ),
            ),
            (
                None,
                _chunk(
                    delta={"tool_calls": [{"index": 0, "function": {"arguments": '{"pedido_id"'}}]}
                ),
            ),
            (
                None,
                _chunk(
                    delta={"tool_calls": [{"index": 0, "function": {"arguments": ': "A-123"}'}}]}
                ),
            ),
            (None, _chunk(delta={}, finish_reason="tool_calls")),
            (
                None,
                {
                    "id": "chatcmpl-1",
                    "object": "chat.completion.chunk",
                    "created": 1,
                    "model": "anthropic/claude-sonnet-5",
                    "choices": [],
                    "usage": _USAGE,
                },
            ),
            (None, "[DONE]"),
        ]
    )


# ─── Caso de contrato ───────────────────────────────────────────────────────


@dataclass(frozen=True)
class ProviderCase:
    name: str
    model_ref: str
    build: Callable[[Responder], ChatProvider]
    text_json: Callable[[], dict[str, Any]]
    tool_json: Callable[[], dict[str, Any]]
    text_stream: Callable[[], str]
    tool_stream: Callable[[], str]
    error_json: Callable[[str], dict[str, Any]]


CASES = (
    ProviderCase(
        name="anthropic",
        model_ref="claude-sonnet-5",
        build=lambda responder: AnthropicProvider(
            "chave-de-teste", http_client=mock_client(responder)
        ),
        text_json=_anthropic_text,
        tool_json=_anthropic_tool,
        text_stream=_anthropic_text_stream,
        tool_stream=_anthropic_tool_stream,
        error_json=lambda msg: {
            "type": "error",
            "error": {"type": "invalid_request_error", "message": msg},
        },
    ),
    ProviderCase(
        name="openrouter",
        model_ref="anthropic/claude-sonnet-5",
        build=lambda responder: OpenRouterProvider(
            "chave-de-teste", http_client=mock_client(responder)
        ),
        text_json=_openai_text,
        tool_json=_openai_tool,
        text_stream=_openai_text_stream,
        tool_stream=_openai_tool_stream,
        error_json=lambda msg: {"error": {"message": msg, "type": "invalid_request_error"}},
    ),
)


@pytest.fixture(params=CASES, ids=[c.name for c in CASES])
def case(request: pytest.FixtureRequest) -> ProviderCase:
    return request.param  # type: ignore[no-any-return]
