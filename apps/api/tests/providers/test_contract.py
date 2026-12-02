"""Suíte de contrato dos adapters de provedor (ADR-0003).

Os **mesmos casos** rodam contra todo adapter. Adicionar um provedor é
escrever o adapter e registrá-lo em `conftest.CASES`: se a suíte passar, o
resto do sistema não precisa saber que ele existe.

Cobre, por adapter: texto, chamada de ferramenta, streaming das duas coisas,
concordância entre `chat()` e `stream()`, contagem de tokens, e a
classificação de erro — que é o que o runtime usa para decidir retry e
fallback.
"""

import httpx2
import pytest

from ai_hub.providers.base import (
    ChatRequest,
    Message,
    TextDeltaEvent,
    ToolCallDeltaEvent,
    ToolCallEndEvent,
    ToolCallStartEvent,
    ToolSchema,
    collect_response,
)
from ai_hub.providers.errors import ProviderError, ProviderErrorKind
from tests.providers.conftest import (
    ProviderCase,
    error_responder,
    json_responder,
    raising_responder,
    sequence_responder,
    sse_responder,
)

TOOL = ToolSchema(
    name="buscar_pedido",
    description="Busca um pedido pelo identificador.",
    input_schema={
        "type": "object",
        "properties": {"pedido_id": {"type": "string"}},
        "required": ["pedido_id"],
    },
)


def _request(case: ProviderCase, **extra: object) -> ChatRequest:
    return ChatRequest(
        model_ref=case.model_ref,
        system="Você é um atendente.",
        messages=[Message.user("Onde está meu pedido A-123?")],
        max_tokens=256,
        **extra,  # type: ignore[arg-type]
    )


async def _drain(provider: object, request: ChatRequest) -> list[object]:
    return [event async for event in provider.stream(request)]  # type: ignore[attr-defined]


# ─── Texto ──────────────────────────────────────────────────────────────────


async def test_texto_simples(case: ProviderCase) -> None:
    provider = case.build(json_responder(case.text_json()))
    try:
        response = await provider.chat(_request(case))
    finally:
        await provider.close()

    assert response.text == "Olá, mundo."
    assert response.tool_calls == []
    assert response.finish_reason == "stop"
    assert response.usage.tokens_in == 120
    assert response.usage.tokens_out == 18
    assert response.provider == case.name
    assert response.raw, "a resposta bruta vai para o span e não pode vir vazia"


async def test_streaming_de_texto(case: ProviderCase) -> None:
    provider = case.build(sse_responder(case.text_stream()))
    try:
        events = await _drain(provider, _request(case))
    finally:
        await provider.close()

    deltas = [e.text for e in events if isinstance(e, TextDeltaEvent)]
    assert "".join(deltas) == "Olá, mundo."
    assert len(deltas) > 1, "o texto precisa chegar em pedaços, não de uma vez"

    collected = collect_response(events)  # type: ignore[arg-type]
    assert collected.text == "Olá, mundo."
    assert collected.finish_reason == "stop"
    assert collected.usage.tokens_in == 120
    assert collected.usage.tokens_out == 18


async def test_chat_e_stream_concordam(case: ProviderCase) -> None:
    """Divergência entre as duas formas é bug clássico de adapter."""
    provider = case.build(
        sequence_responder([json_responder(case.text_json()), sse_responder(case.text_stream())])
    )
    try:
        direct = await provider.chat(_request(case))
        streamed = collect_response(await _drain(provider, _request(case)))  # type: ignore[arg-type]
    finally:
        await provider.close()

    assert direct.text == streamed.text
    assert direct.finish_reason == streamed.finish_reason
    assert direct.usage.tokens_in == streamed.usage.tokens_in
    assert direct.usage.tokens_out == streamed.usage.tokens_out


# ─── Ferramentas ────────────────────────────────────────────────────────────


async def test_chamada_de_ferramenta(case: ProviderCase) -> None:
    provider = case.build(json_responder(case.tool_json()))
    try:
        response = await provider.chat(_request(case, tools=[TOOL]))
    finally:
        await provider.close()

    assert response.finish_reason == "tool_use"
    assert len(response.tool_calls) == 1
    call = response.tool_calls[0]
    assert call.name == "buscar_pedido"
    # Argumento chega como objeto, independente de o fornecedor mandar string.
    assert call.arguments == {"pedido_id": "A-123"}


async def test_streaming_de_ferramenta(case: ProviderCase) -> None:
    provider = case.build(sse_responder(case.tool_stream()))
    try:
        events = await _drain(provider, _request(case, tools=[TOOL]))
    finally:
        await provider.close()

    starts = [e for e in events if isinstance(e, ToolCallStartEvent)]
    ends = [e for e in events if isinstance(e, ToolCallEndEvent)]
    assert len(starts) == 1 and starts[0].name == "buscar_pedido"
    assert len(ends) == 1
    # O JSON vem fragmentado no stream e precisa ser remontado pelo adapter.
    assert ends[0].arguments == {"pedido_id": "A-123"}
    assert [e for e in events if isinstance(e, ToolCallDeltaEvent)], (
        "os fragmentos de argumento precisam ser emitidos, para a UI poder "
        "mostrar a ferramenta sendo montada"
    )

    collected = collect_response(events)  # type: ignore[arg-type]
    assert collected.tool_calls[0].arguments == {"pedido_id": "A-123"}
    assert collected.finish_reason == "tool_use"


# ─── Classificação de erro ──────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("status", "esperado", "retentavel"),
    [
        (429, ProviderErrorKind.RATE_LIMITED, True),
        (529, ProviderErrorKind.OVERLOADED, True),
        (503, ProviderErrorKind.OVERLOADED, True),
        (500, ProviderErrorKind.UPSTREAM_ERROR, True),
        (401, ProviderErrorKind.AUTH_FAILED, False),
        (404, ProviderErrorKind.MODEL_NOT_FOUND, False),
        (400, ProviderErrorKind.INVALID_REQUEST, False),
    ],
)
async def test_erro_normalizado(
    case: ProviderCase,
    status: int,
    esperado: ProviderErrorKind,
    retentavel: bool,
) -> None:
    provider = case.build(error_responder(status, case.error_json("falhou")))
    try:
        with pytest.raises(ProviderError) as exc_info:
            await provider.chat(_request(case))
    finally:
        await provider.close()

    error = exc_info.value
    assert error.kind is esperado
    assert error.retryable is retentavel, (
        f"{case.name}: {status} deveria ser {'retentável' if retentavel else 'definitivo'}"
    )
    assert error.provider == case.name
    assert error.status_code == status


async def test_contexto_excedido_e_distinguido_de_400_generico(
    case: ProviderCase,
) -> None:
    """Contexto grande demais pede compactar e tentar; 400 comum, não.

    Tratar os dois como o mesmo erro faria o runtime desistir de um pedido que
    ainda tinha salvação.
    """
    provider = case.build(
        error_responder(400, case.error_json("prompt is too long: maximum context length exceeded"))
    )
    try:
        with pytest.raises(ProviderError) as exc_info:
            await provider.chat(_request(case))
    finally:
        await provider.close()

    assert exc_info.value.kind is ProviderErrorKind.CONTEXT_LENGTH_EXCEEDED
    assert not exc_info.value.retryable


async def test_timeout_e_retentavel(case: ProviderCase) -> None:
    provider = case.build(raising_responder(httpx2.ReadTimeout("estourou")))
    try:
        with pytest.raises(ProviderError) as exc_info:
            await provider.chat(_request(case))
    finally:
        await provider.close()

    assert exc_info.value.kind is ProviderErrorKind.TIMEOUT
    assert exc_info.value.retryable


async def test_falha_de_conexao_e_retentavel(case: ProviderCase) -> None:
    provider = case.build(raising_responder(httpx2.ConnectError("sem rota")))
    try:
        with pytest.raises(ProviderError) as exc_info:
            await provider.chat(_request(case))
    finally:
        await provider.close()

    assert exc_info.value.kind is ProviderErrorKind.UPSTREAM_ERROR
    assert exc_info.value.retryable


async def test_erro_em_streaming_tambem_e_normalizado(case: ProviderCase) -> None:
    provider = case.build(error_responder(429, case.error_json("devagar")))
    try:
        with pytest.raises(ProviderError) as exc_info:
            await _drain(provider, _request(case))
    finally:
        await provider.close()

    assert exc_info.value.kind is ProviderErrorKind.RATE_LIMITED
    assert exc_info.value.retryable


# ─── Nenhum SDK vaza para cima ──────────────────────────────────────────────


def test_dominio_nao_importa_sdk_de_fornecedor() -> None:
    """O critério de aceite do desenho da ADR-0003, verificado automaticamente.

    Se este teste falhar, alguém acoplou o domínio a um fornecedor e trocar de
    modelo deixou de ser configuração.
    """
    import pathlib

    raiz = pathlib.Path(__file__).resolve().parents[2] / "src" / "ai_hub"
    permitido = {
        "providers/anthropic.py",
        "providers/openrouter.py",
        "providers/catalog.py",
    }
    proibidos = ("import anthropic", "import openai", "from anthropic", "from openai")

    violacoes = []
    for arquivo in raiz.rglob("*.py"):
        relativo = arquivo.relative_to(raiz).as_posix()
        if relativo in permitido:
            continue
        for linha_num, linha in enumerate(arquivo.read_text(encoding="utf-8").splitlines(), 1):
            if linha.strip().startswith(proibidos):
                violacoes.append(f"{relativo}:{linha_num}: {linha.strip()}")

    assert not violacoes, "SDK de fornecedor fora dos adapters:\n" + "\n".join(violacoes)
