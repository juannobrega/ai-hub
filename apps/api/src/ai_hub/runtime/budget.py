"""Tetos de execução (ADR-0009).

Três limites, todos obrigatórios e sem opção de "ilimitado": iterações,
tempo e custo. Um agente em loop e uma rotina mal configurada gastam muito
dinheiro muito rápido **sem gerar erro** — a falha aparece na fatura, não no
log. Limite que pode ser desligado não é limite.

O custo é verificado **antes** de cada chamada, com o gasto acumulado: parar
depois de estourar já gastou.
"""

import time
from dataclasses import dataclass, field
from decimal import Decimal
from enum import StrEnum


class LimitKind(StrEnum):
    ITERATIONS = "max_iterations"
    TIMEOUT = "timeout_s"
    COST = "max_cost_usd"


class LimitExceededError(Exception):
    """Interrompe a execução. O motivo vai para o trace, não para a fatura."""

    def __init__(self, kind: LimitKind, limit: float, reached: float) -> None:
        mensagens = {
            LimitKind.ITERATIONS: (
                f"Teto de {int(limit)} iterações atingido. O agente continuou "
                "pedindo ferramentas sem chegar a uma resposta."
            ),
            LimitKind.TIMEOUT: f"Teto de {limit:g}s atingido após {reached:.1f}s.",
            LimitKind.COST: (
                f"Teto de custo de US$ {limit:.4f} seria ultrapassado "
                f"(já gastos US$ {reached:.4f})."
            ),
        }
        super().__init__(mensagens[kind])
        self.kind = kind
        self.limit = limit
        self.reached = reached


@dataclass(slots=True)
class Budget:
    max_iterations: int
    timeout_s: float
    max_cost_usd: Decimal | None
    """Nulo desliga só a checagem de custo — e só acontece quando nenhum
    modelo da cadeia tem preço configurado, caso em que checar seria fingir
    precisão que não existe."""

    iterations: int = 0
    spent_usd: Decimal = field(default_factory=lambda: Decimal(0))
    _started: float = field(default_factory=time.monotonic)

    @property
    def elapsed_s(self) -> float:
        return time.monotonic() - self._started

    @property
    def remaining_s(self) -> float:
        return max(0.0, self.timeout_s - self.elapsed_s)

    def check_before_call(self) -> None:
        """Verifica o que dá para verificar antes de gastar."""
        if self.iterations >= self.max_iterations:
            raise LimitExceededError(LimitKind.ITERATIONS, self.max_iterations, self.iterations)
        if self.elapsed_s >= self.timeout_s:
            raise LimitExceededError(LimitKind.TIMEOUT, self.timeout_s, self.elapsed_s)
        if self.max_cost_usd is not None and self.spent_usd >= self.max_cost_usd:
            raise LimitExceededError(
                LimitKind.COST, float(self.max_cost_usd), float(self.spent_usd)
            )

    def record_call(self, cost: Decimal | None) -> None:
        self.iterations += 1
        if cost is not None:
            self.spent_usd += cost
