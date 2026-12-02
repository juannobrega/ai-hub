"""Contrato comum das etapas."""

from dataclasses import dataclass, field
from typing import Any, Protocol
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from ai_hub.db.models import AgentPipeline, Model
from ai_hub.pipeline.contracts import StepName


class StepBlockedError(Exception):
    """A etapa precisa de uma resposta do usuário para continuar.

    Não é falha: o pipeline fica em `awaiting_input` e retoma de onde parou
    quando a resposta chegar.
    """

    def __init__(self, questions: list[dict[str, Any]]) -> None:
        super().__init__("o pipeline precisa de uma resposta")
        self.questions = questions


class StepFailedError(Exception):
    """A etapa não conseguiu produzir seu artefato."""

    def __init__(self, message: str, *, retryable: bool = True) -> None:
        super().__init__(message)
        self.retryable = retryable


@dataclass(slots=True)
class StepContext:
    """O que uma etapa recebe.

    `artifacts` traz o que as etapas anteriores produziram, pela chave do
    nome da etapa. Vem do banco, não de memória: o pipeline pode ter sido
    retomado depois de um reinício.
    """

    session: AsyncSession
    pipeline: AgentPipeline
    workspace_id: UUID
    worker_model: Model
    artifacts: dict[str, Any] = field(default_factory=dict)
    answers: dict[str, Any] = field(default_factory=dict)

    def artifact(self, name: StepName) -> Any:
        valor = self.artifacts.get(str(name))
        if valor is None:
            raise StepFailedError(
                f"A etapa '{name}' precisa do resultado de '{name}', que não existe.",
                retryable=False,
            )
        return valor


@dataclass(slots=True)
class StepOutcome:
    artifact: dict[str, Any]
    tokens_in: int = 0
    tokens_out: int = 0
    cost: Any = None
    model_ref: str | None = None


class Step(Protocol):
    name: StepName

    async def run(self, ctx: StepContext) -> StepOutcome: ...
