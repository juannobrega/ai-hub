"""Cadeia de fallback entre modelos e provedores.

A ordem vem de `providers.priority` + `models.fallback_order`. O que estes
testes fixam é o **comportamento sob falha**, que é a razão de a cadeia
existir: quando vale trocar de candidato, quando vale repetir o mesmo, e
quando é melhor falhar honestamente.
"""

from collections.abc import AsyncIterator
from typing import Any

import pytest

from ai_hub.db.models import Model, Provider
from ai_hub.providers.base import (
    ChatEvent,
    ChatRequest,
    ChatResponse,
    Message,
    MessageEndEvent,
    MessageStartEvent,
    TextDeltaEvent,
    Usage,
)
from ai_hub.providers.errors import ProviderError, ProviderErrorKind
from ai_hub.providers.execution import (
    Candidate,
    ChainExhaustedError,
    execute_chat,
    execute_stream,
)


class FakeProvider:
    """Provedor roteirizado: cada item é uma exceção ou um texto de resposta."""

    def __init__(self, slug: str, script: list[Exception | str]) -> None:
        self.slug = slug
        self._script = list(script)
        self.calls = 0

    def _next(self) -> Exception | str:
        item = self._script[min(self.calls, len(self._script) - 1)]
        self.calls += 1
        return item

    async def chat(self, request: ChatRequest) -> ChatResponse:
        item = self._next()
        if isinstance(item, Exception):
            raise item
        return ChatResponse(
            text=item,
            finish_reason="stop",
            usage=Usage(tokens_in=10, tokens_out=5),
            model_ref=request.model_ref,
            provider=self.slug,
        )

    async def _gen(self, request: ChatRequest) -> AsyncIterator[ChatEvent]:
        item = self._next()
        yield MessageStartEvent(model_ref=request.model_ref, provider=self.slug)
        if isinstance(item, Exception):
            raise item
        yield TextDeltaEvent(text=item)
        yield MessageEndEvent(finish_reason="stop")

    def stream(self, request: ChatRequest) -> AsyncIterator[ChatEvent]:
        return self._gen(request)

    async def close(self) -> None:
        return None


class PartialStreamProvider(FakeProvider):
    """Emite texto e **depois** falha — o caso do ponto sem volta."""

    async def _gen(self, request: ChatRequest) -> AsyncIterator[ChatEvent]:
        self.calls += 1
        yield MessageStartEvent(model_ref=request.model_ref, provider=self.slug)
        yield TextDeltaEvent(text="metade da resposta")
        raise ProviderError(ProviderErrorKind.OVERLOADED, "caiu no meio", provider=self.slug)


def _candidate(position: int, slug: str, model_ref: str, provider: Any) -> Candidate:
    return Candidate(
        position=position,
        provider_row=Provider(
            slug=slug, kind="anthropic", display_name=slug, priority=position * 10
        ),
        model=Model(model_ref=model_ref, display_name=model_ref, fallback_order=1),
        client=provider,
    )


def _request(candidate: Candidate) -> ChatRequest:
    return ChatRequest(
        model_ref=candidate.model.model_ref,
        messages=[Message.user("oi")],
        max_tokens=64,
    )


@pytest.fixture(autouse=True)
def _sem_espera(monkeypatch: pytest.MonkeyPatch) -> None:
    """Backoff real tornaria a suíte lenta sem testar nada a mais."""

    async def _noop(_seconds: float) -> None:
        return None

    monkeypatch.setattr("ai_hub.providers.execution.asyncio.sleep", _noop)


def _erro(kind: ProviderErrorKind, slug: str = "p1") -> ProviderError:
    return ProviderError(kind, f"falha {kind}", provider=slug)


# ─── Retry no mesmo candidato ───────────────────────────────────────────────


async def test_erro_transitorio_repete_o_mesmo_modelo_antes_de_trocar() -> None:
    primeiro = FakeProvider("p1", [_erro(ProviderErrorKind.RATE_LIMITED), "ok do primeiro"])
    segundo = FakeProvider("p2", ["nunca chamado"])
    chain = [_candidate(1, "p1", "haiku", primeiro), _candidate(2, "p2", "sonnet", segundo)]

    result = await execute_chat(chain, _request)

    assert result.response.text == "ok do primeiro"
    assert result.candidate.label == "p1/haiku"
    assert not result.used_fallback, "não houve troca de candidato, só repetição"
    assert segundo.calls == 0
    assert len(result.attempts) == 2
    assert result.attempts[0].error_kind == "rate_limited"
    assert result.attempts[1].succeeded


async def test_esgotadas_as_tentativas_passa_ao_proximo_candidato() -> None:
    primeiro = FakeProvider("p1", [_erro(ProviderErrorKind.OVERLOADED)])
    segundo = FakeProvider("p2", ["resposta do fallback"])
    chain = [_candidate(1, "p1", "haiku", primeiro), _candidate(2, "p2", "sonnet", segundo)]

    result = await execute_chat(chain, _request, max_attempts=2)

    assert result.response.text == "resposta do fallback"
    assert result.used_fallback
    assert result.candidate.label == "p2/sonnet"
    # Duas tentativas no primeiro + uma no segundo: o trace mostra tudo.
    assert [a.candidate_label for a in result.attempts] == ["p1/haiku", "p1/haiku", "p2/sonnet"]
    assert primeiro.calls == 2


# ─── Quando vale e quando não vale trocar ───────────────────────────────────


@pytest.mark.parametrize(
    "kind",
    [
        ProviderErrorKind.RATE_LIMITED,
        ProviderErrorKind.OVERLOADED,
        ProviderErrorKind.TIMEOUT,
        ProviderErrorKind.UPSTREAM_ERROR,
        # Contexto excedido vale trocar: o próximo pode ter janela maior.
        ProviderErrorKind.CONTEXT_LENGTH_EXCEEDED,
        # Credencial inválida vale trocar: cada provedor tem a sua.
        ProviderErrorKind.AUTH_FAILED,
        ProviderErrorKind.MODEL_NOT_FOUND,
    ],
)
async def test_falhas_que_justificam_fallback(kind: ProviderErrorKind) -> None:
    chain = [
        _candidate(1, "p1", "haiku", FakeProvider("p1", [_erro(kind)])),
        _candidate(2, "p2", "sonnet", FakeProvider("p2", ["salvou"])),
    ]
    result = await execute_chat(chain, _request, max_attempts=1)
    assert result.response.text == "salvou"
    assert result.used_fallback


@pytest.mark.parametrize(
    "kind",
    [
        # Bug nosso (schema de ferramenta, parâmetro inválido): repetir em
        # outro modelo dá o mesmo erro e só gasta dinheiro.
        ProviderErrorKind.INVALID_REQUEST,
        # Moderação é decisão de política, não indisponibilidade.
        ProviderErrorKind.CONTENT_FILTERED,
    ],
)
async def test_falhas_que_nao_justificam_fallback(kind: ProviderErrorKind) -> None:
    segundo = FakeProvider("p2", ["não deveria ser chamado"])
    chain = [
        _candidate(1, "p1", "haiku", FakeProvider("p1", [_erro(kind)])),
        _candidate(2, "p2", "sonnet", segundo),
    ]

    with pytest.raises(ChainExhaustedError) as exc_info:
        await execute_chat(chain, _request, max_attempts=1)

    assert segundo.calls == 0, "erro determinístico não deve consumir a cadeia"
    assert exc_info.value.last_error is not None
    assert exc_info.value.last_error.kind is kind


async def test_erro_determinístico_nao_e_repetido_no_mesmo_candidato() -> None:
    provider = FakeProvider("p1", [_erro(ProviderErrorKind.INVALID_REQUEST)])
    with pytest.raises(ChainExhaustedError):
        await execute_chat([_candidate(1, "p1", "haiku", provider)], _request, max_attempts=3)
    assert provider.calls == 1


# ─── Cadeia esgotada ────────────────────────────────────────────────────────


async def test_cadeia_esgotada_relata_tudo_que_tentou() -> None:
    chain = [
        _candidate(1, "p1", "haiku", FakeProvider("p1", [_erro(ProviderErrorKind.OVERLOADED)])),
        _candidate(2, "p2", "sonnet", FakeProvider("p2", [_erro(ProviderErrorKind.RATE_LIMITED)])),
    ]

    with pytest.raises(ChainExhaustedError) as exc_info:
        await execute_chat(chain, _request, max_attempts=1)

    erro = exc_info.value
    assert [a.candidate_label for a in erro.attempts] == ["p1/haiku", "p2/sonnet"]
    assert "p1/haiku" in str(erro) and "p2/sonnet" in str(erro)
    assert erro.last_error is not None


async def test_cadeia_vazia_falha_explicitamente() -> None:
    with pytest.raises(ChainExhaustedError):
        await execute_chat([], _request)


async def test_requisicao_e_montada_por_candidato() -> None:
    """`model_ref` e limites acompanham o modelo: o teto de um haiku não é o
    de um opus, e reusar a requisição do primeiro quebraria o segundo."""
    vistos: list[str] = []

    def build(candidate: Candidate) -> ChatRequest:
        vistos.append(candidate.model.model_ref)
        return _request(candidate)

    chain = [
        _candidate(1, "p1", "haiku", FakeProvider("p1", [_erro(ProviderErrorKind.TIMEOUT)])),
        _candidate(2, "p2", "opus", FakeProvider("p2", ["ok"])),
    ]
    await execute_chat(chain, build, max_attempts=1)
    assert vistos == ["haiku", "opus"]


# ─── Streaming ──────────────────────────────────────────────────────────────


async def test_streaming_faz_fallback_antes_de_emitir_conteudo() -> None:
    chain = [
        _candidate(1, "p1", "haiku", FakeProvider("p1", [_erro(ProviderErrorKind.OVERLOADED)])),
        _candidate(2, "p2", "sonnet", FakeProvider("p2", ["texto do fallback"])),
    ]

    eventos = [e async for e in execute_stream(chain, _request, max_attempts=1)]
    texto = "".join(e.text for e in eventos if isinstance(e, TextDeltaEvent))

    assert texto == "texto do fallback"


async def test_streaming_nao_faz_fallback_depois_de_emitir_conteudo() -> None:
    """Ponto sem volta.

    Trocar de modelo no meio produziria uma resposta costurada de dois modelos
    diferentes — pior que um erro honesto, e impossível de depurar depois.
    """
    segundo = FakeProvider("p2", ["continuação de outro modelo"])
    chain = [
        _candidate(1, "p1", "haiku", PartialStreamProvider("p1", [])),
        _candidate(2, "p2", "sonnet", segundo),
    ]

    recebidos: list[str] = []
    with pytest.raises(ChainExhaustedError):
        async for event in execute_stream(chain, _request, max_attempts=1):
            if isinstance(event, TextDeltaEvent):
                recebidos.append(event.text)

    assert recebidos == ["metade da resposta"], "o que já saiu não é descartado"
    assert segundo.calls == 0, "não pode costurar saída de dois modelos"


async def test_streaming_registra_tentativas_para_o_trace() -> None:
    vistas = []
    chain = [
        _candidate(1, "p1", "haiku", FakeProvider("p1", [_erro(ProviderErrorKind.TIMEOUT)])),
        _candidate(2, "p2", "sonnet", FakeProvider("p2", ["ok"])),
    ]

    async for _ in execute_stream(chain, _request, max_attempts=1, on_attempt=vistas.append):
        pass

    assert [(a.candidate_label, a.error_kind) for a in vistas] == [
        ("p1/haiku", "timeout"),
        ("p2/sonnet", None),
    ]
