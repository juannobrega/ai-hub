"""Eventos emitidos durante a execução de um agente.

Superconjunto dos eventos de provedor: acrescenta o que é do Hub — início e
fim de iteração, execução de ferramenta, troca de modelo por fallback, e o
resultado final com custo. A API os reemite como SSE sem traduzir.
"""

from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field


class RunStarted(BaseModel):
    type: Literal["run_started"] = "run_started"
    run_id: UUID
    agent_slug: str
    version: int
    model_ref: str
    provider: str


class IterationStarted(BaseModel):
    type: Literal["iteration_started"] = "iteration_started"
    iteration: int
    model_ref: str


class TextDelta(BaseModel):
    type: Literal["text_delta"] = "text_delta"
    text: str


class ToolStarted(BaseModel):
    type: Literal["tool_started"] = "tool_started"
    id: str
    name: str
    arguments: dict[str, Any] = Field(default_factory=dict)


class ToolFinished(BaseModel):
    type: Literal["tool_finished"] = "tool_finished"
    id: str
    name: str
    status: Literal["ok", "error"]
    result: str
    duration_ms: int


class FallbackUsed(BaseModel):
    """Troca de modelo. Emitido para que a interface mostre: fallback que
    ninguém percebe é provedor primário fora do ar por uma semana."""

    type: Literal["fallback_used"] = "fallback_used"
    from_model: str
    to_model: str
    reason: str


class RunFinished(BaseModel):
    type: Literal["run_finished"] = "run_finished"
    run_id: UUID
    status: Literal["succeeded", "failed"]
    text: str | None = None
    tokens_in: int = 0
    tokens_out: int = 0
    cost_usd: Decimal | None = None
    iterations: int = 0
    duration_ms: int = 0
    used_fallback: bool = False


class RunFailed(BaseModel):
    type: Literal["run_failed"] = "run_failed"
    run_id: UUID
    kind: str
    message: str
    partial_text: str | None = None


RunEvent = (
    RunStarted
    | IterationStarted
    | TextDelta
    | ToolStarted
    | ToolFinished
    | FallbackUsed
    | RunFinished
    | RunFailed
)
