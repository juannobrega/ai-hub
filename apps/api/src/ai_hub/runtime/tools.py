"""Ferramentas nativas da F1.

São as que não dependem de configuração nem de credencial. As ferramentas de
catálogo — HTTP, OpenAPI, MCP — chegam na F3; o retrieval, na F2.

Cada uma declara o próprio schema. A **descrição** vai para o prompt: é o que
o modelo lê para decidir se chama, e descrição vaga produz chamada errada.
"""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from zoneinfo import ZoneInfo

from ai_hub.providers.base import ToolSchema

ToolFn = Callable[[dict[str, Any]], Awaitable[str]]


@dataclass(frozen=True, slots=True)
class NativeTool:
    schema: ToolSchema
    run: ToolFn
    side_effect: str = "read"


class ToolError(Exception):
    """Falha de ferramenta. Volta ao modelo como resultado, não derruba o run:
    o agente costuma saber contornar, e abortar desperdiça o trabalho feito."""


# ─── data e hora ────────────────────────────────────────────────────────────


async def _agora(args: dict[str, Any]) -> str:
    fuso = str(args.get("timezone") or "America/Sao_Paulo")
    try:
        tz = ZoneInfo(fuso)
    except Exception as exc:
        raise ToolError(f"Fuso horário desconhecido: {fuso!r}.") from exc
    agora = datetime.now(UTC).astimezone(tz)
    return agora.strftime("%Y-%m-%d %H:%M:%S %Z (%A)")


AGORA = NativeTool(
    schema=ToolSchema(
        name="agora",
        description=(
            "Devolve a data e a hora atuais. Use sempre que a resposta depender "
            "de 'hoje', 'amanhã', dia da semana ou prazo — o modelo não sabe a "
            "data por conta própria."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "timezone": {
                    "type": "string",
                    "description": "Fuso IANA, ex.: America/Sao_Paulo. Padrão: America/Sao_Paulo.",
                }
            },
        },
    ),
    run=_agora,
)


# ─── cálculo ────────────────────────────────────────────────────────────────

_PERMITIDOS = set("0123456789.+-*/() %")


async def _calcular(args: dict[str, Any]) -> str:
    expressao = str(args.get("expressao", "")).strip()
    if not expressao:
        raise ToolError("Informe a expressão a calcular.")
    # Lista de permissão em vez de bloqueio: `eval` com entrada vinda de um
    # modelo é superfície de execução remota, e bloquear o que se lembra de
    # proibir sempre deixa algo passar.
    if not set(expressao) <= _PERMITIDOS:
        proibidos = "".join(sorted(set(expressao) - _PERMITIDOS))
        raise ToolError(
            f"A expressão só pode conter números e os operadores + - * / ( ) %. "
            f"Encontrado: {proibidos!r}"
        )
    if len(expressao) > 200:
        raise ToolError("Expressão longa demais.")
    try:
        resultado = eval(expressao, {"__builtins__": {}}, {})
    except ZeroDivisionError as exc:
        raise ToolError("Divisão por zero.") from exc
    except Exception as exc:
        raise ToolError(f"Expressão inválida: {exc}") from exc
    return str(resultado)


CALCULAR = NativeTool(
    schema=ToolSchema(
        name="calcular",
        description=(
            "Avalia uma expressão aritmética. Use para somar valores, aplicar "
            "percentuais e converter unidades — modelos erram conta longa."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "expressao": {
                    "type": "string",
                    "description": "Ex.: (1250 + 380) * 1.1",
                }
            },
            "required": ["expressao"],
        },
    ),
    run=_calcular,
)


NATIVE_TOOLS: dict[str, NativeTool] = {
    AGORA.schema.name: AGORA,
    CALCULAR.schema.name: CALCULAR,
}


def resolve_tools(names: list[str]) -> list[NativeTool]:
    """Resolve nomes em ferramentas, ignorando o que não existe mais.

    Ignorar em vez de falhar é deliberado: uma ferramenta removida do catálogo
    não deve impedir o agente de responder o que ainda consegue.
    """
    return [NATIVE_TOOLS[name] for name in names if name in NATIVE_TOOLS]
