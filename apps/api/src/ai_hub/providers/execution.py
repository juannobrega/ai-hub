"""Cadeia de fallback entre modelos e provedores.

A cadeia é **global e ordenada**, montada de duas colunas:

    providers.priority      ordem entre provedores (menor tenta primeiro)
    models.fallback_order   ordem dentro do provedor

Exemplo: Anthropic (prioridade 10) com haiku em 1 e sonnet em 2, e OpenRouter
(prioridade 20) com sonnet em 1, produz:

    1. anthropic/haiku      ← tenta primeiro
    2. anthropic/sonnet     ← haiku falhou
    3. openrouter/sonnet    ← o provedor inteiro está fora

Dentro de cada candidato há retry com backoff para erro transitório. Esgotado
o candidato, passa-se ao seguinte.
"""

import asyncio
import random
import time
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass, field
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ai_hub.db.models import Model, Provider
from ai_hub.logging import get_logger
from ai_hub.providers.base import (
    ChatEvent,
    ChatProvider,
    ChatRequest,
    ChatResponse,
    TextDeltaEvent,
    ToolCallStartEvent,
)
from ai_hub.providers.errors import ProviderError, ProviderErrorKind
from ai_hub.providers.registry import ProviderRegistry
from ai_hub.providers.registry import registry as default_registry

log = get_logger(__name__)

MAX_ATTEMPTS_PER_CANDIDATE = 3
BASE_BACKOFF_S = 0.5
MAX_BACKOFF_S = 8.0

# Vale trocar de candidato: a causa é do caminho ou do modelo, e outro pode
# funcionar. Contexto excedido entra aqui porque o próximo candidato pode ter
# janela maior; auth_failed também, porque cada provedor tem credencial própria.
_WORTH_FALLBACK = frozenset(
    {
        ProviderErrorKind.RATE_LIMITED,
        ProviderErrorKind.OVERLOADED,
        ProviderErrorKind.TIMEOUT,
        ProviderErrorKind.UPSTREAM_ERROR,
        ProviderErrorKind.CONTEXT_LENGTH_EXCEEDED,
        ProviderErrorKind.AUTH_FAILED,
        ProviderErrorKind.MODEL_NOT_FOUND,
        ProviderErrorKind.UNKNOWN,
    }
)

# Não vale: repetir em outro modelo dá o mesmo resultado e só gasta dinheiro.
# `invalid_request` é bug nosso (schema de ferramenta, parâmetro inválido);
# `content_filtered` é decisão de política, não indisponibilidade.
_FATAL = frozenset({ProviderErrorKind.INVALID_REQUEST, ProviderErrorKind.CONTENT_FILTERED})


@dataclass(slots=True)
class Candidate:
    position: int
    provider_row: Provider
    model: Model
    client: ChatProvider

    @property
    def label(self) -> str:
        return f"{self.provider_row.slug}/{self.model.model_ref}"


@dataclass(slots=True)
class Attempt:
    """Uma tentativa, para o trace. Fallback invisível é fallback perigoso."""

    candidate_label: str
    provider_slug: str
    model_ref: str
    attempt: int
    duration_ms: int
    error_kind: str | None = None
    error_message: str | None = None
    retryable: bool = False

    @property
    def succeeded(self) -> bool:
        return self.error_kind is None


class ChainExhaustedError(Exception):
    """Todos os candidatos falharam. Carrega o histórico para o trace."""

    def __init__(self, attempts: list[Attempt], last: ProviderError | None) -> None:
        tried = ", ".join(dict.fromkeys(a.candidate_label for a in attempts)) or "nenhum"
        detail = f"{last.kind}: {last.message}" if last else "sem detalhe"
        super().__init__(f"Cadeia esgotada após tentar [{tried}]. Último erro — {detail}")
        self.attempts = attempts
        self.last_error = last


@dataclass(slots=True)
class ChainResult:
    response: ChatResponse
    candidate: Candidate
    attempts: list[Attempt] = field(default_factory=list)

    @property
    def used_fallback(self) -> bool:
        return self.candidate.position > 1


# ─── Montagem da cadeia ─────────────────────────────────────────────────────


async def resolve_chain(
    session: AsyncSession,
    workspace_id: UUID,
    *,
    registry: ProviderRegistry | None = None,
    start_model_id: UUID | None = None,
) -> list[Candidate]:
    """Monta a cadeia na ordem configurada.

    `start_model_id` coloca um modelo específico à frente — é o caso do agente
    que escolheu seu primário: ele tenta primeiro, e a cadeia configurada serve
    de rede de segurança a partir dali.
    """
    reg = registry or default_registry

    rows = (
        await session.execute(
            select(Model, Provider)
            .join(Provider, Provider.id == Model.provider_id)
            .where(
                Provider.workspace_id == workspace_id,
                Provider.enabled.is_(True),
                Provider.archived_at.is_(None),
                Model.enabled.is_(True),
                Model.deprecated_at.is_(None),
                Model.modality == "chat",
                Model.fallback_order.isnot(None),
            )
            .order_by(Provider.priority, Model.fallback_order, Model.model_ref)
        )
    ).all()

    ordered: list[tuple[Model, Provider]] = list(rows)

    if start_model_id is not None:
        primary = next(((m, p) for m, p in ordered if m.id == start_model_id), None)
        if primary is None:
            resolved = await reg.resolve(session, start_model_id)
            primary = (resolved.model, resolved.provider_row)
            ordered.insert(0, primary)
        else:
            ordered.remove(primary)
            ordered.insert(0, primary)

    candidates: list[Candidate] = []
    for model, provider_row in ordered:
        try:
            client = reg.build(provider_row)
        except ProviderError as exc:
            # Credencial ausente ou tipo inválido: o candidato não entra na
            # cadeia, mas isso não invalida os outros. Registrar é o que
            # permite explicar depois por que a cadeia era menor do que parecia.
            log.warning(
                "candidato fora da cadeia",
                provider=provider_row.slug,
                model=model.model_ref,
                motivo=exc.message[:120],
            )
            continue
        candidates.append(
            Candidate(
                position=len(candidates) + 1,
                provider_row=provider_row,
                model=model,
                client=client,
            )
        )
    return candidates


def _backoff_delay(attempt: int, error: ProviderError) -> float:
    """Backoff exponencial com jitter; respeita `Retry-After` se vier."""
    if error.retry_after_s is not None:
        return float(min(error.retry_after_s, MAX_BACKOFF_S))
    base: float = min(BASE_BACKOFF_S * (2.0 ** (attempt - 1)), MAX_BACKOFF_S)
    return base * (0.5 + random.random() / 2)


def _should_continue(error: ProviderError) -> bool:
    return error.kind not in _FATAL and error.kind in _WORTH_FALLBACK


# ─── Execução ───────────────────────────────────────────────────────────────


async def execute_chat(
    chain: list[Candidate],
    build_request: Callable[[Candidate], ChatRequest],
    *,
    max_attempts: int = MAX_ATTEMPTS_PER_CANDIDATE,
) -> ChainResult:
    """Percorre a cadeia até obter resposta.

    `build_request` recebe o candidato para que `model_ref` e `max_tokens`
    acompanhem o modelo — o teto de saída de um haiku não é o de um opus.
    """
    if not chain:
        raise ChainExhaustedError([], None)

    attempts: list[Attempt] = []
    last_error: ProviderError | None = None

    for candidate in chain:
        request = build_request(candidate)

        for attempt in range(1, max_attempts + 1):
            started = time.monotonic()
            try:
                response = await candidate.client.chat(request)
            except ProviderError as exc:
                elapsed = int((time.monotonic() - started) * 1000)
                attempts.append(
                    Attempt(
                        candidate_label=candidate.label,
                        provider_slug=candidate.provider_row.slug,
                        model_ref=candidate.model.model_ref,
                        attempt=attempt,
                        duration_ms=elapsed,
                        error_kind=str(exc.kind),
                        error_message=exc.message[:300],
                        retryable=exc.retryable,
                    )
                )
                last_error = exc
                log.warning(
                    "tentativa falhou",
                    candidato=candidate.label,
                    tentativa=attempt,
                    tipo=str(exc.kind),
                    retentavel=exc.retryable,
                )

                if exc.retryable and attempt < max_attempts:
                    await asyncio.sleep(_backoff_delay(attempt, exc))
                    continue
                if _should_continue(exc):
                    break  # próximo candidato
                raise ChainExhaustedError(attempts, exc) from exc

            attempts.append(
                Attempt(
                    candidate_label=candidate.label,
                    provider_slug=candidate.provider_row.slug,
                    model_ref=candidate.model.model_ref,
                    attempt=attempt,
                    duration_ms=int((time.monotonic() - started) * 1000),
                )
            )
            if candidate.position > 1:
                log.info(
                    "respondido por fallback",
                    candidato=candidate.label,
                    posicao=candidate.position,
                )
            return ChainResult(response=response, candidate=candidate, attempts=attempts)

    raise ChainExhaustedError(attempts, last_error)


async def execute_stream(
    chain: list[Candidate],
    build_request: Callable[[Candidate], ChatRequest],
    *,
    max_attempts: int = MAX_ATTEMPTS_PER_CANDIDATE,
    on_attempt: Callable[[Attempt], None] | None = None,
) -> AsyncIterator[ChatEvent]:
    """Mesma cadeia, em streaming.

    **Regra do ponto sem volta:** o fallback só acontece enquanto nada de
    conteúdo foi emitido. Depois do primeiro token ou da primeira chamada de
    ferramenta, trocar de modelo produziria uma resposta costurada de dois
    modelos diferentes — pior que um erro honesto. A partir daí o erro sobe.
    """
    if not chain:
        raise ChainExhaustedError([], None)

    attempts: list[Attempt] = []
    last_error: ProviderError | None = None

    for candidate in chain:
        request = build_request(candidate)

        for attempt in range(1, max_attempts + 1):
            started = time.monotonic()
            emitted = False
            try:
                async for event in candidate.client.stream(request):
                    if isinstance(event, TextDeltaEvent | ToolCallStartEvent):
                        emitted = True
                    yield event
            except ProviderError as exc:
                record = Attempt(
                    candidate_label=candidate.label,
                    provider_slug=candidate.provider_row.slug,
                    model_ref=candidate.model.model_ref,
                    attempt=attempt,
                    duration_ms=int((time.monotonic() - started) * 1000),
                    error_kind=str(exc.kind),
                    error_message=exc.message[:300],
                    retryable=exc.retryable,
                )
                attempts.append(record)
                last_error = exc
                if on_attempt is not None:
                    on_attempt(record)

                if emitted:
                    # Ponto sem volta: não há como retomar sem costurar saídas.
                    log.warning(
                        "falha após emitir conteúdo; sem fallback",
                        candidato=candidate.label,
                        tipo=str(exc.kind),
                    )
                    raise ChainExhaustedError(attempts, exc) from exc

                if exc.retryable and attempt < max_attempts:
                    await asyncio.sleep(_backoff_delay(attempt, exc))
                    continue
                if _should_continue(exc):
                    break
                raise ChainExhaustedError(attempts, exc) from exc
            else:
                record = Attempt(
                    candidate_label=candidate.label,
                    provider_slug=candidate.provider_row.slug,
                    model_ref=candidate.model.model_ref,
                    attempt=attempt,
                    duration_ms=int((time.monotonic() - started) * 1000),
                )
                attempts.append(record)
                if on_attempt is not None:
                    on_attempt(record)
                return

    raise ChainExhaustedError(attempts, last_error)


__all__ = [
    "Attempt",
    "Candidate",
    "ChainExhaustedError",
    "ChainResult",
    "execute_chat",
    "execute_stream",
    "resolve_chain",
]
