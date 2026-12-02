"""Gravação de run e spans (ADR-0006).

O trace é tela de produto, não telemetria: é com ele que alguém responde "por
que o agente respondeu isso?" sem abrir o banco. Por isso cada span guarda o
**prompt exato enviado ao provedor**, e não um resumo.

Todo payload passa pela redação de segredos antes de ser gravado. Sem isso,
basta um resultado de ferramenta trazer um token para a credencial aparecer
na interface.
"""

import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any, Self
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from ai_hub.db.models import Run, Span
from ai_hub.domain.ids import uuid7
from ai_hub.logging import get_logger
from ai_hub.security.secrets import registry as secret_registry

log = get_logger(__name__)


def _redact(value: Any) -> Any:
    return secret_registry.redact_obj(value)


class SpanHandle:
    """Span aberto, à espera do resultado."""

    def __init__(self, recorder: "RunRecorder", span: Span) -> None:
        self._recorder = recorder
        self.span = span
        self._started = time.monotonic()

    def set_input(self, value: Any) -> None:
        self.span.input = _redact(value)

    def finish(
        self,
        *,
        output: Any = None,
        status: str = "ok",
        attributes: dict[str, Any] | None = None,
        tokens_in: int | None = None,
        tokens_out: int | None = None,
        cost: Decimal | None = None,
    ) -> None:
        self.span.status = status
        self.span.ended_at = datetime.now(UTC)
        self.span.duration_ms = int((time.monotonic() - self._started) * 1000)
        if output is not None:
            self.span.output = _redact(output)
        if attributes:
            self.span.attributes = {**self.span.attributes, **_redact(attributes)}
        self.span.tokens_in = tokens_in
        self.span.tokens_out = tokens_out
        self.span.cost_usd = cost


class RunRecorder:
    """Dono do run e dos seus spans durante a execução."""

    def __init__(self, session: AsyncSession, run: Run) -> None:
        self._session = session
        self.run = run
        self._sequence = 0
        self._stack: list[Span] = []
        self.costs: list[Decimal | None] = []

    @classmethod
    async def start(
        cls,
        session: AsyncSession,
        *,
        workspace_id: UUID,
        kind: str,
        subject_kind: str,
        subject_id: UUID,
        subject_version: int | None,
        trigger_source: str,
        payload: dict[str, Any] | None = None,
        actor_user_id: UUID | None = None,
        conversation_id: UUID | None = None,
        parent_run_id: UUID | None = None,
    ) -> Self:
        run = Run(
            id=uuid7(),
            workspace_id=workspace_id,
            kind=kind,
            subject_kind=subject_kind,
            subject_id=subject_id,
            subject_version=subject_version,
            trigger_source=trigger_source,
            status="running",
            input=_redact(payload),
            actor_user_id=actor_user_id,
            conversation_id=conversation_id,
            parent_run_id=parent_run_id,
            started_at=datetime.now(UTC),
        )
        session.add(run)
        await session.flush()
        return cls(session, run)

    @asynccontextmanager
    async def span(
        self, kind: str, name: str, *, attributes: dict[str, Any] | None = None
    ) -> AsyncIterator[SpanHandle]:
        """Abre um span aninhado no que estiver aberto.

        Em caso de exceção o span é fechado como `error` e o erro sobe: um
        span pendurado em `running` para sempre é pior que nenhum span.
        """
        self._sequence += 1
        span = Span(
            id=uuid7(),
            run_id=self.run.id,
            parent_span_id=self._stack[-1].id if self._stack else None,
            kind=kind,
            name=name,
            status="running",
            sequence=self._sequence,
            attributes=_redact(attributes or {}),
            started_at=datetime.now(UTC),
        )
        self._session.add(span)
        self._stack.append(span)
        handle = SpanHandle(self, span)
        try:
            yield handle
        except Exception as exc:
            if span.status == "running":
                handle.finish(
                    status="error",
                    output={"erro": str(exc)[:1000], "tipo": type(exc).__name__},
                )
            raise
        finally:
            self._stack.pop()
            if span.status == "running":
                handle.finish()
            if span.kind == "llm":
                self.costs.append(span.cost_usd)

    async def finish(
        self,
        *,
        status: str,
        output: dict[str, Any] | None = None,
        error: dict[str, Any] | None = None,
        tokens_in: int = 0,
        tokens_out: int = 0,
        cost: Decimal | None,
        iterations: int = 0,
        used_fallback: bool = False,
    ) -> Run:
        run = self.run
        run.status = status
        run.output = _redact(output)
        run.error = _redact(error)
        run.tokens_in = tokens_in
        run.tokens_out = tokens_out
        run.cost_usd = cost
        run.iterations = iterations
        run.used_fallback = used_fallback
        run.finished_at = datetime.now(UTC)
        if run.started_at is not None:
            run.duration_ms = int((run.finished_at - run.started_at).total_seconds() * 1000)
        await self._session.flush()
        log.info(
            "run concluído",
            run_id=str(run.id),
            status=status,
            iteracoes=iterations,
            tokens=f"{tokens_in}/{tokens_out}",
            custo=str(cost) if cost is not None else "—",
            fallback=used_fallback,
        )
        return run
