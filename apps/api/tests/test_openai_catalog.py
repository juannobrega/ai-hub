"""Catálogo da OpenAI.

`GET /v1/models` devolve só id, dono e data — nada de preço, janela de
contexto ou suporte a ferramenta. Sem esses campos o catálogo não serve para
escolher modelo nem para apurar custo, e custo desconhecido contamina o
monitoramento inteiro. Por isso a resposta é cruzada com uma tabela de
referência, e estes testes fixam o comportamento desse cruzamento.
"""

from ai_hub.providers.catalog import OPENAI_MODELS, parse_openai_models


def _payload(*ids: str) -> dict[str, object]:
    return {"object": "list", "data": [{"id": i, "object": "model"} for i in ids]}


class TestCruzamento:
    def test_modelo_conhecido_sai_com_preco_e_capacidade(self) -> None:
        [m] = parse_openai_models(_payload("gpt-5.2"))
        assert m.price_in_per_mtok == 1.25
        assert m.price_out_per_mtok == 10.0
        assert m.supports_tools
        assert m.context_window == 400_000

    def test_modelo_desconhecido_sai_sem_preco(self) -> None:
        """Sem preço é diferente de de graça: o monitoramento conta essas
        execuções como custo não apurado, em vez de somar zero."""
        [m] = parse_openai_models(_payload("gpt-6-experimental"))
        assert m.price_in_per_mtok is None
        assert m.price_out_per_mtok is None
        assert m.model_ref == "gpt-6-experimental"

    def test_modelo_da_tabela_que_a_conta_nao_ve_fica_de_fora(self) -> None:
        """Oferecer um modelo que a credencial não alcança produz falha na
        primeira chamada — pior que não oferecer."""
        refs = {m.model_ref for m in parse_openai_models(_payload("gpt-4.1"))}
        assert refs == {"gpt-4.1"}
        assert len(OPENAI_MODELS) > 1


class TestFiltro:
    def test_descarta_o_que_nao_e_chat(self) -> None:
        # O Hub só executa `chat`; deixá-los passar faria a seleção de modelo
        # oferecer um gerador de imagem para um agente de texto.
        payload = _payload(
            "gpt-5.2",
            "dall-e-3",
            "whisper-1",
            "tts-1-hd",
            "text-embedding-3-large",
            "omni-moderation-latest",
            "gpt-4o-realtime-preview",
            "gpt-4o-transcribe",
        )
        assert [m.model_ref for m in parse_openai_models(payload)] == ["gpt-5.2"]

    def test_ignora_entrada_malformada(self) -> None:
        payload = {"data": [{"id": ""}, {"nao_e_dict": True}, "texto solto", {"id": "gpt-5.2"}]}
        assert [m.model_ref for m in parse_openai_models(payload)] == ["gpt-5.2"]

    def test_payload_vazio_nao_quebra(self) -> None:
        assert parse_openai_models({}) == []
        assert parse_openai_models({"data": []}) == []


def test_ordena_por_identificador() -> None:
    """Ordem estável deixa a tela previsível entre sincronizações."""
    refs = [m.model_ref for m in parse_openai_models(_payload("o4-mini", "gpt-4.1", "gpt-5.2"))]
    assert refs == sorted(refs)


def test_tabela_de_referencia_tem_preco_em_todos() -> None:
    """Um modelo curado sem preço anularia o motivo de a tabela existir."""
    for spec in OPENAI_MODELS:
        assert spec.price_in_per_mtok is not None, spec.model_ref
        assert spec.price_out_per_mtok is not None, spec.model_ref
