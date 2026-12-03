"""O que a operação do agente revela sobre o que ele precisa ganhar.

Fecha o ciclo entre monitoramento e evolução. Hoje a melhoria de um agente
depende de alguém notar o problema, lembrar dele e escrever um pedido; os
dados para notar já estão em `runs` e `spans`, e ninguém os lê.

A regra de desenho é a mesma do resto: **observar e propor, nunca decidir**.
Cada achado vem com a evidência que o sustenta e com um texto pronto para
alimentar o pipeline de evolução — mas quem manda evoluir é uma pessoa, que
pode ler a evidência e discordar.

Nada aqui chama modelo. São consultas sobre o que já foi gravado, e o custo
de uma tela de diagnóstico não pode depender de inferência.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Literal
from uuid import UUID

from sqlalchemy import ColumnElement, func, literal_column, select
from sqlalchemy.ext.asyncio import AsyncSession

from ai_hub.db.models import Run, Span

Severidade = Literal["high", "medium", "low"]


def _pararam(n: int) -> str:
    return "execução parou" if n == 1 else "execuções pararam"


@dataclass(frozen=True)
class Insight:
    kind: str
    severity: Severidade
    title: str
    detail: str
    """Com os números concretos. "Falhas ocorrem" não é achado; "5 de 12
    execuções estouraram o teto de 2 iterações" é."""
    evidence: list[str] = field(default_factory=list)
    """Amostras reais — é o que permite discordar do diagnóstico."""
    suggestion: str = ""
    """Texto pronto para o pipeline de evolução. Escrito como alguém
    descreveria o problema, porque é isso que o pipeline sabe ler."""
    affected_runs: int = 0


async def _falhas_por_tipo(
    session: AsyncSession, agent_id: UUID, desde: datetime
) -> list[tuple[str, int, list[str]]]:
    """Falhas agrupadas por tipo, com duas mensagens de exemplo.

    `literal_column` em vez de `Run.error["kind"].astext`: o SQLAlchemy
    vincula a chave JSON como parâmetro e emite um bind diferente no SELECT e
    no GROUP BY, então o Postgres não reconhece as duas como a mesma
    expressão e recusa a consulta.
    """
    kind: ColumnElement[str] = literal_column("runs.error->>'kind'")
    mensagem: ColumnElement[str] = literal_column("runs.error->>'message'")

    resultado = await session.execute(
        select(
            kind.label("kind"),
            func.count().label("total"),
            func.array_agg(mensagem).label("mensagens"),
        )
        .where(
            Run.subject_kind == "agent",
            Run.subject_id == agent_id,
            Run.status == "failed",
            Run.queued_at >= desde,
            Run.error.isnot(None),
        )
        .group_by(kind)
        .order_by(func.count().desc())
    )
    return [
        (
            str(linha.kind or "desconhecido"),
            int(linha.total),
            [str(m) for m in (linha.mensagens or []) if m][:2],
        )
        for linha in resultado.all()
    ]


async def _ferramentas_com_erro(
    session: AsyncSession, agent_id: UUID, desde: datetime
) -> list[tuple[str, int, list[str]]]:
    linhas = (
        await session.execute(
            select(
                Span.name,
                func.count().label("total"),
                func.array_agg(Span.output["erro"].astext).label("erros"),
            )
            .join(Run, Run.id == Span.run_id)
            .where(
                Run.subject_kind == "agent",
                Run.subject_id == agent_id,
                Run.queued_at >= desde,
                Span.kind == "tool",
                Span.status == "error",
            )
            .group_by(Span.name)
            .order_by(func.count().desc())
        )
    ).all()
    return [(linha.name, int(linha.total), [e for e in linha.erros if e][:2]) for linha in linhas]


async def analyze(session: AsyncSession, agent_id: UUID, *, days: int = 7) -> list[Insight]:
    """Achados sobre o agente na janela, do mais grave ao menos."""
    desde = datetime.now(UTC) - timedelta(days=days)

    totais = (
        await session.execute(
            select(
                func.count().label("runs"),
                func.count().filter(Run.status == "failed").label("falhas"),
                func.count().filter(Run.used_fallback).label("fallback"),
            ).where(
                Run.subject_kind == "agent",
                Run.subject_id == agent_id,
                Run.queued_at >= desde,
            )
        )
    ).one()
    total = int(totais.runs)
    if total == 0:
        return []

    achados: list[Insight] = []

    # ─── Teto de iterações ──────────────────────────────────────────────────
    for kind, quantas, mensagens in await _falhas_por_tipo(session, agent_id, desde):
        if kind == "max_iterations":
            achados.append(
                Insight(
                    kind="iteration_ceiling",
                    severity="high",
                    title="O agente esbarra no teto de iterações",
                    detail=(
                        f"{quantas} de {total} {_pararam(quantas)} por atingir o limite "
                        "de idas e voltas com ferramentas. O agente não chegou a responder."
                    ),
                    evidence=mensagens,
                    suggestion=(
                        "O agente está ficando preso em ciclos de ferramenta e não "
                        "conclui a resposta. Ele precisa decidir com menos chamadas: "
                        "quando a informação já estiver na conversa, responder em vez "
                        "de consultar de novo; e quando uma ferramenta falhar duas "
                        "vezes seguidas, explicar a limitação em vez de insistir."
                    ),
                    affected_runs=quantas,
                )
            )
        elif kind in ("budget_exceeded", "timeout"):
            achados.append(
                Insight(
                    kind=kind,
                    severity="high",
                    title=(
                        "O agente estoura o teto de custo"
                        if kind == "budget_exceeded"
                        else "O agente estoura o tempo limite"
                    ),
                    detail=f"{quantas} de {total} execuções terminaram assim.",
                    evidence=mensagens,
                    suggestion=(
                        "O agente está gastando mais do que o teto permite por "
                        "execução. Ele precisa ser mais direto: menos consultas "
                        "intermediárias e resposta mais objetiva."
                        if kind == "budget_exceeded"
                        else "O agente está demorando além do limite. Ele precisa "
                        "responder de forma mais direta, com menos etapas."
                    ),
                    affected_runs=quantas,
                )
            )
        else:
            achados.append(
                Insight(
                    kind="failures",
                    severity="medium",
                    title=f"Falhas do tipo '{kind}'",
                    detail=f"{quantas} de {total} execuções falharam assim.",
                    evidence=mensagens,
                    affected_runs=quantas,
                )
            )

    # ─── Ferramenta chamada errado ──────────────────────────────────────────
    for nome, quantas, erros in await _ferramentas_com_erro(session, agent_id, desde):
        achados.append(
            Insight(
                kind="tool_errors",
                severity="high" if quantas >= total else "medium",
                title=f"A ferramenta '{nome}' está sendo chamada errado",
                detail=(
                    f"{quantas} chamadas de '{nome}' voltaram com erro. O agente está "
                    "passando argumentos que a ferramenta não aceita — cada uma dessas "
                    "chamadas é uma iteração gasta sem resultado."
                ),
                evidence=erros,
                suggestion=(
                    f"O agente usa a ferramenta '{nome}' com argumentos inválidos e "
                    "desperdiça iterações. As instruções precisam dizer exatamente o "
                    f"que '{nome}' aceita e o que fazer quando o que ele tem em mãos "
                    "não cabe nesse formato."
                ),
                affected_runs=quantas,
            )
        )

    # ─── Resposta cortada ───────────────────────────────────────────────────
    truncadas = (
        await session.execute(
            select(func.count())
            .select_from(Span)
            .join(Run, Run.id == Span.run_id)
            .where(
                Run.subject_kind == "agent",
                Run.subject_id == agent_id,
                Run.queued_at >= desde,
                Span.kind == "llm",
                Span.attributes["finish_reason"].astext == "length",
            )
        )
    ).scalar_one()
    if truncadas:
        achados.append(
            Insight(
                kind="truncation",
                severity="medium",
                title="Respostas estão sendo cortadas no limite de tokens",
                detail=(
                    f"{truncadas} resposta atingiu o teto de saída e parou no meio. "
                    "Quem recebe vê um texto que termina sem terminar."
                    if truncadas == 1
                    else f"{truncadas} respostas atingiram o teto de saída e pararam no "
                    "meio. Quem recebe vê um texto que termina sem terminar."
                ),
                suggestion=(
                    "As respostas do agente estão sendo cortadas por excederem o "
                    "limite de tamanho. Ele precisa ser mais conciso — priorizar o "
                    "essencial e oferecer detalhar depois, em vez de tentar cobrir "
                    "tudo de uma vez."
                ),
                affected_runs=int(truncadas),
            )
        )

    # ─── Fallback ───────────────────────────────────────────────────────────
    fallback = int(totais.fallback)
    if fallback:
        proporcao = fallback / total * 100
        achados.append(
            Insight(
                kind="fallback",
                severity="high" if proporcao >= 25 else "low",
                title="O modelo primário está falhando",
                detail=(
                    f"{fallback} de {total} execuções ({proporcao:.0f}%) foram atendidas "
                    "por um modelo de fallback. O agente respondeu, mas não com o modelo "
                    "que foi escolhido para ele."
                ),
                suggestion="",
                affected_runs=fallback,
            )
        )

    ordem = {"high": 0, "medium": 1, "low": 2}
    achados.sort(key=lambda i: (ordem[i.severity], -i.affected_runs))
    return achados
