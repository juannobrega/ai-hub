"""Viabilidade: o que o pedido exige contra o que a plataforma faz.

A falha que estes testes protegem é silenciosa por natureza. Um agente de
geração de vídeo construído sobre modelos de texto passa na validação e passa
na avaliação — o avaliador também é de texto — e entrega um agente que
descreve vídeos em vez de gerá-los. Só quem conversa com ele descobre.
"""

import pytest

from ai_hub.domain.capabilities import Availability, Capability, vocabulary
from ai_hub.pipeline.contracts import STEP_ORDER, CapabilityCheck, StepName
from ai_hub.pipeline.steps.feasibility import _mensagem


class TestVocabulario:
    def test_a_etapa_de_viabilidade_vem_logo_depois_da_intencao(self) -> None:
        """Falhar cedo é o ponto: barrar na etapa 2 custa uma chamada de
        modelo, barrar na nona custa o pipeline inteiro."""
        assert STEP_ORDER[0] == StepName.INTENT
        assert STEP_ORDER[1] == StepName.FEASIBILITY

    def test_vocabulario_lista_todas_as_capacidades(self) -> None:
        texto = vocabulary()
        for capacidade in Capability:
            assert f"- {capacidade.value}" in texto

    def test_vocabulario_cobre_o_que_costuma_ser_pedido(self) -> None:
        """Se o vocabulário não tem o termo, o modelo escolhe o mais próximo
        e a conferência passa por engano."""
        for nome in (
            "video_generation",
            "image_generation",
            "audio_transcription",
            "speech_synthesis",
            "web_search",
            "code_execution",
            "file_upload",
            "email_messaging",
            "knowledge_retrieval",
            "scheduled_execution",
        ):
            assert Capability(nome)


class TestBloqueio:
    """`Status.blocks` decide se o pipeline para."""

    @pytest.mark.parametrize(
        ("disponibilidade", "barra"),
        [
            (Availability.AVAILABLE, False),
            (Availability.PARTIAL, False),
            (Availability.PLANNED, True),
            (Availability.UNAVAILABLE, True),
        ],
    )
    def test_o_que_barra(self, disponibilidade: Availability, barra: bool) -> None:
        from ai_hub.domain.capabilities import Status

        status = Status(
            capability=Capability.TEXT_GENERATION,
            availability=disponibilidade,
            label="x",
        )
        assert status.blocks is barra

    def test_parcial_nao_barra_porque_ainda_entrega(self) -> None:
        """Capacidade com ressalva produz um agente que funciona, só que com
        limite — vale avisar, não vale recusar."""
        from ai_hub.domain.capabilities import Status

        assert not Status(
            capability=Capability.IMAGE_UNDERSTANDING,
            availability=Availability.PARTIAL,
            label="analisar imagens",
            reason="o chat não aceita envio de imagem",
        ).blocks


class TestMensagem:
    """A recusa precisa dizer o que não dá, por quê, e o que fazer em vez
    disso. Sem a terceira parte a pessoa fica sem saída."""

    VIDEO = CapabilityCheck(
        capability="video_generation",
        label="gerar vídeos",
        availability="unavailable",
        reason="Nenhum provedor de síntese de vídeo está integrado.",
        alternative="O agente pode escrever roteiro e storyboard descrito.",
    )
    BASE = CapabilityCheck(
        capability="knowledge_retrieval",
        label="consultar uma base de conhecimento",
        availability="planned",
        reason="Bases de conhecimento ainda não foram construídas.",
        alternative="O conhecimento pode entrar nas instruções, se for estável.",
        phase="F2",
    )

    def test_diz_o_que_nao_da(self) -> None:
        assert "gerar vídeos" in _mensagem([self.VIDEO])

    def test_diz_por_que(self) -> None:
        assert "síntese de vídeo está integrado" in _mensagem([self.VIDEO])

    def test_diz_o_que_fazer_em_vez_disso(self) -> None:
        assert "roteiro e storyboard" in _mensagem([self.VIDEO])

    def test_menciona_a_fase_quando_esta_no_roadmap(self) -> None:
        """ "Ainda não" é uma resposta diferente de "não" — e muda o que a
        pessoa faz a seguir."""
        texto = _mensagem([self.BASE])
        assert "ainda não" in texto
        assert "fase F2" in texto

    def test_nao_promete_fase_para_o_que_nao_tem(self) -> None:
        assert "fase" not in _mensagem([self.VIDEO])

    def test_conta_quando_sao_varias(self) -> None:
        texto = _mensagem([self.VIDEO, self.BASE])
        assert "2 coisas" in texto
        assert "gerar vídeos" in texto and "base de conhecimento" in texto

    def test_singular_quando_e_uma_so(self) -> None:
        assert "O pedido exige algo" in _mensagem([self.VIDEO])
