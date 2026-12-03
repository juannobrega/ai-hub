"""Saneamento do JSON Schema enviado à saída estruturada da Anthropic.

O caso que originou o módulo: a cadeia de fallback fez a Anthropic atender
uma etapa do pipeline que antes era da OpenRouter, e a requisição voltou 400
com `output_config.format.schema: For 'array' type, property 'maxItems' is
not supported`. O `maxItems` vinha de um `Field(max_length=...)` de Pydantic,
três níveis abaixo, dentro de `$defs`.
"""

from typing import Any

from pydantic import BaseModel, Field

from ai_hub.providers.anthropic import sanitize_schema


class Cenario(BaseModel):
    id: str = Field(min_length=1, max_length=40)
    entrada: str
    critico: bool = False


class Avaliacao(BaseModel):
    cenarios: list[Cenario] = Field(max_length=8, min_length=1)
    nota: float = Field(ge=0, le=10)
    resumo: str = Field(default="", max_length=500)


def _chaves(node: Any) -> set[str]:
    """Toda chave que aparece em qualquer profundidade."""
    if isinstance(node, dict):
        return set(node) | {c for v in node.values() for c in _chaves(v)}
    if isinstance(node, list):
        return {c for item in node for c in _chaves(item)}
    return set()


class TestSaneamento:
    def test_remove_a_restricao_que_derrubou_a_requisicao(self) -> None:
        schema = Avaliacao.model_json_schema()
        assert "maxItems" in _chaves(schema), "o caso precisa existir para ser testado"
        assert "maxItems" not in _chaves(sanitize_schema(schema))

    def test_alcanca_restricao_aninhada_em_defs(self) -> None:
        schema = Avaliacao.model_json_schema()
        assert "maxLength" in _chaves(schema)
        assert "maxLength" not in _chaves(sanitize_schema(schema))

    def test_preserva_a_forma(self) -> None:
        """O que define o formato tem de sobreviver: tipo, propriedades,
        obrigatoriedade e as referências entre definições."""
        limpo = sanitize_schema(Avaliacao.model_json_schema())
        assert isinstance(limpo, dict)
        assert limpo["type"] == "object"
        assert set(limpo["properties"]) == {"cenarios", "nota", "resumo"}
        assert limpo["properties"]["cenarios"]["type"] == "array"
        assert "$defs" in limpo
        assert set(limpo["$defs"]["Cenario"]["properties"]) == {"id", "entrada", "critico"}
        assert limpo["required"] == Avaliacao.model_json_schema()["required"]

    def test_nao_altera_o_original(self) -> None:
        """O schema é reutilizado na validação da resposta; mutá-lo aqui
        afrouxaria a validação de verdade."""
        schema = Avaliacao.model_json_schema()
        antes = repr(schema)
        sanitize_schema(schema)
        assert repr(schema) == antes

    def test_schema_sem_restricao_passa_intacto(self) -> None:
        simples = {"type": "object", "properties": {"a": {"type": "string"}}}
        assert sanitize_schema(simples) == simples

    def test_aguenta_valores_que_nao_sao_dicionario(self) -> None:
        assert sanitize_schema(None) is None
        assert sanitize_schema([1, "a", {"maxItems": 3, "type": "array"}]) == [
            1,
            "a",
            {"type": "array"},
        ]
