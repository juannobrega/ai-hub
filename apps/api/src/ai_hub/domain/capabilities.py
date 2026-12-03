"""O que o Hub consegue atender hoje — e o que não consegue.

Existe para impedir um tipo específico de falha silenciosa: alguém pede um
agente que gere vídeo, o pipeline projeta, escreve o prompt, publica, e o que
nasce é um agente de texto que *descreve* vídeos. Tecnicamente válido,
inteiramente inútil, e a pessoa só descobre conversando com ele.

Duas decisões de desenho:

1. **Vocabulário fechado.** A etapa de intenção escolhe de uma lista fixa, e
   a verificação é uma consulta de dicionário — determinística, sem custo e
   testável. Deixar o modelo escrever a capacidade em texto livre devolveria
   "geração de vídeo", "criar vídeos", "produção audiovisual" para a mesma
   coisa, e nenhuma delas casaria com nada.

2. **Derivado do estado real sempre que possível.** Visão depende de haver
   modelo com visão habilitado; ferramentas dependem do que está registrado.
   Uma lista escrita à mão envelhece em silêncio e passa a mentir — que é
   exatamente o defeito que este módulo tenta corrigir.

O que é estaticamente indisponível é indisponível por ausência de adaptador,
não por configuração: nenhum provedor do Hub expõe síntese de vídeo, e
habilitar um modelo não muda isso.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ai_hub.db.models import Model, Provider
from ai_hub.runtime.tools import NATIVE_TOOLS


class Capability(StrEnum):
    """Vocabulário fechado do que um pedido pode exigir."""

    # Núcleo — o que a plataforma é
    TEXT_GENERATION = "text_generation"
    STRUCTURED_OUTPUT = "structured_output"
    TOOL_CALLING = "tool_calling"
    CONVERSATION_MEMORY = "conversation_memory"

    # Ferramentas nativas
    CALCULATION = "calculation"
    CURRENT_DATETIME = "current_datetime"

    # Multimodal
    IMAGE_UNDERSTANDING = "image_understanding"
    IMAGE_GENERATION = "image_generation"
    VIDEO_GENERATION = "video_generation"
    VIDEO_UNDERSTANDING = "video_understanding"
    AUDIO_TRANSCRIPTION = "audio_transcription"
    SPEECH_SYNTHESIS = "speech_synthesis"
    MUSIC_GENERATION = "music_generation"

    # Acesso ao mundo
    WEB_SEARCH = "web_search"
    WEB_BROWSING = "web_browsing"
    CODE_EXECUTION = "code_execution"
    FILE_UPLOAD = "file_upload"
    EXTERNAL_API_CALL = "external_api_call"
    DATABASE_ACCESS = "database_access"
    EMAIL_MESSAGING = "email_messaging"

    # Recursos do Hub ainda não construídos
    KNOWLEDGE_RETRIEVAL = "knowledge_retrieval"
    PERSISTENT_MEMORY = "persistent_memory"
    MULTI_AGENT = "multi_agent"
    SCHEDULED_EXECUTION = "scheduled_execution"
    HUMAN_APPROVAL = "human_approval"


class Availability(StrEnum):
    AVAILABLE = "available"
    PARTIAL = "partial"
    """Existe, com limite que muda o resultado — precisa ser dito."""
    PLANNED = "planned"
    """Está no roadmap. Não serve hoje, mas o pedido não é absurdo."""
    UNAVAILABLE = "unavailable"
    """Nenhum provedor do Hub faz isso. Não adianta esperar."""


@dataclass(frozen=True)
class Status:
    capability: Capability
    availability: Availability
    label: str
    """Como dizer a capacidade para quem não é técnico."""
    reason: str = ""
    """Por que não dá. Vazio quando dá."""
    alternative: str = ""
    """O que a pessoa pode fazer em vez disso. É a parte que resolve o
    problema dela; dizer só "não dá" devolve a pessoa para o começo."""
    phase: str = ""
    """Fase do roadmap, quando `planned`."""

    @property
    def blocks(self) -> bool:
        """Impede o agente de existir de forma honesta."""
        return self.availability in (Availability.UNAVAILABLE, Availability.PLANNED)


# Capacidades que nenhum adaptador do Hub expõe. Não dependem de
# configuração: são ausência de integração, e é por isso que ficam estáticas.
_SEM_ADAPTADOR: dict[Capability, tuple[str, str, str]] = {
    Capability.IMAGE_GENERATION: (
        "gerar imagens",
        "Os provedores integrados (Anthropic e OpenRouter) são de texto; "
        "nenhum modelo de geração de imagem está conectado ao Hub.",
        "O agente pode escrever o enunciado da imagem (prompt) para você usar "
        "numa ferramenta de imagem, ou descrever a peça em detalhe.",
    ),
    Capability.VIDEO_GENERATION: (
        "gerar vídeos",
        "Nenhum provedor de síntese de vídeo está integrado, e habilitar um "
        "modelo de texto não muda isso.",
        "O agente pode escrever roteiro, storyboard descrito cena a cena e "
        "narração — o que alimenta uma ferramenta de vídeo depois.",
    ),
    Capability.VIDEO_UNDERSTANDING: (
        "assistir e analisar vídeos",
        "Os modelos conectados leem texto e, alguns, imagem — nenhum recebe vídeo.",
        "Com a transcrição do vídeo em texto, o agente analisa o conteúdo.",
    ),
    Capability.AUDIO_TRANSCRIPTION: (
        "transcrever áudio",
        "Nenhum modelo de fala para texto está integrado.",
        "Com a transcrição pronta, o agente faz o resto — resumo, extração, classificação.",
    ),
    Capability.SPEECH_SYNTHESIS: (
        "falar em voz",
        "Nenhum provedor de síntese de voz está integrado.",
        "O agente entrega o texto pronto para locução.",
    ),
    Capability.MUSIC_GENERATION: (
        "compor música",
        "Nenhum provedor de áudio generativo está integrado.",
        "",
    ),
    Capability.WEB_SEARCH: (
        "pesquisar na internet",
        "Não há ferramenta de busca registrada; o agente responde do que o "
        "modelo já sabe, com o corte de conhecimento dele.",
        "Colando o texto da fonte na conversa, o agente trabalha em cima dela. "
        "Busca entra quando ferramentas externas existirem (fase F3).",
    ),
    Capability.WEB_BROWSING: (
        "abrir páginas da web",
        "Não há ferramenta de navegação registrada.",
        "Cole o conteúdo da página na conversa.",
    ),
    Capability.CODE_EXECUTION: (
        "executar código",
        "Não há sandbox de execução no Hub. O agente escreve código, mas não "
        "roda — e afirmar que testou seria mentira.",
        "O agente escreve o código e explica como validar. Para contas, a "
        "ferramenta `calcular` existe e é executada de verdade.",
    ),
    Capability.FILE_UPLOAD: (
        "receber arquivos",
        "O chat aceita texto; não há envio de arquivo nem extração de PDF, planilha ou documento.",
        "Cole o conteúdo como texto na conversa.",
    ),
}

# Está no caminho, com fase. O pedido é legítimo e a resposta é "ainda não".
_PLANEJADAS: dict[Capability, tuple[str, str, str, str]] = {
    Capability.KNOWLEDGE_RETRIEVAL: (
        "consultar uma base de conhecimento",
        "Bases de conhecimento ainda não foram construídas, então o agente "
        "não tem onde buscar o documento que você citaria.",
        "O conhecimento pode entrar nas instruções do agente, se for estável "
        "e couber no prompt. Para documentos que mudam, espere a fase.",
        "F2",
    ),
    Capability.EXTERNAL_API_CALL: (
        "chamar um sistema externo",
        "Ferramentas externas (HTTP, OpenAPI, MCP) ainda não existem; o "
        "agente só tem as ferramentas nativas.",
        "Se o dado puder ser colado na conversa, o agente trabalha com ele.",
        "F3",
    ),
    Capability.DATABASE_ACCESS: (
        "consultar um banco de dados",
        "Não há ferramenta de acesso a dados registrada.",
        "Cole o resultado da consulta na conversa.",
        "F3",
    ),
    Capability.EMAIL_MESSAGING: (
        "enviar e-mail ou mensagem",
        "Não há ferramenta de envio registrada. O agente redige, não envia — "
        "e um agente que diz ter enviado sem enviar é pior que nenhum.",
        "O agente escreve a mensagem pronta para você enviar.",
        "F3",
    ),
    Capability.MULTI_AGENT: (
        "coordenar vários agentes",
        "Orquestração entre agentes ainda não existe.",
        "Crie os agentes separados e use um de cada vez.",
        "F4",
    ),
    Capability.SCHEDULED_EXECUTION: (
        "rodar sozinho em horários",
        "Rotinas e gatilhos ainda não existem; o agente responde quando alguém fala com ele.",
        "A invocação pela API já funciona — dá para agendar por fora.",
        "F5",
    ),
    Capability.HUMAN_APPROVAL: (
        "pedir aprovação humana antes de agir",
        "O fluxo de aprovação acompanha as ferramentas que escrevem em "
        "sistemas, que ainda não existem.",
        "Sem ação externa, não há o que aprovar: o agente devolve texto.",
        "F3",
    ),
}

_ROTULOS_DISPONIVEIS: dict[Capability, str] = {
    Capability.TEXT_GENERATION: "entender e escrever texto",
    Capability.STRUCTURED_OUTPUT: "devolver resposta em formato fixo (JSON)",
    Capability.TOOL_CALLING: "usar ferramentas",
    Capability.CONVERSATION_MEMORY: "lembrar da conversa em andamento",
    Capability.CALCULATION: "fazer contas",
    Capability.CURRENT_DATETIME: "saber a data e hora atuais",
    Capability.IMAGE_UNDERSTANDING: "analisar imagens",
    Capability.PERSISTENT_MEMORY: "lembrar entre conversas",
}


async def assess(session: AsyncSession, workspace_id: UUID) -> dict[Capability, Status]:
    """Situação de cada capacidade neste workspace, agora.

    O que depende de configuração é consultado; o que depende de integração
    inexistente é constante.
    """
    com_visao = (
        await session.execute(
            select(func.count())
            .select_from(Model)
            .join(Provider, Provider.id == Model.provider_id)
            .where(
                Provider.workspace_id == workspace_id,
                Provider.enabled.is_(True),
                Model.enabled.is_(True),
                Model.supports_vision.is_(True),
            )
        )
    ).scalar_one()

    com_ferramentas = (
        await session.execute(
            select(func.count())
            .select_from(Model)
            .join(Provider, Provider.id == Model.provider_id)
            .where(
                Provider.workspace_id == workspace_id,
                Provider.enabled.is_(True),
                Model.enabled.is_(True),
                Model.supports_tools.is_(True),
            )
        )
    ).scalar_one()

    situacao: dict[Capability, Status] = {}

    for capacidade in (
        Capability.TEXT_GENERATION,
        Capability.STRUCTURED_OUTPUT,
        Capability.CONVERSATION_MEMORY,
    ):
        situacao[capacidade] = Status(
            capability=capacidade,
            availability=Availability.AVAILABLE,
            label=_ROTULOS_DISPONIVEIS[capacidade],
        )

    situacao[Capability.TOOL_CALLING] = (
        Status(
            capability=Capability.TOOL_CALLING,
            availability=Availability.AVAILABLE,
            label=_ROTULOS_DISPONIVEIS[Capability.TOOL_CALLING],
        )
        if com_ferramentas
        else Status(
            capability=Capability.TOOL_CALLING,
            availability=Availability.UNAVAILABLE,
            label=_ROTULOS_DISPONIVEIS[Capability.TOOL_CALLING],
            reason="Nenhum modelo habilitado suporta chamada de ferramenta.",
            alternative="Habilite um modelo com suporte a ferramentas em Provedores.",
        )
    )

    situacao[Capability.IMAGE_UNDERSTANDING] = (
        Status(
            capability=Capability.IMAGE_UNDERSTANDING,
            availability=Availability.PARTIAL,
            label=_ROTULOS_DISPONIVEIS[Capability.IMAGE_UNDERSTANDING],
            reason=(
                "Há modelo com visão habilitado, mas o chat do Hub ainda não "
                "aceita envio de imagem — só pela API."
            ),
            alternative="Pela API, a imagem pode ser enviada na mensagem.",
        )
        if com_visao
        else Status(
            capability=Capability.IMAGE_UNDERSTANDING,
            availability=Availability.UNAVAILABLE,
            label=_ROTULOS_DISPONIVEIS[Capability.IMAGE_UNDERSTANDING],
            reason="Nenhum modelo habilitado aceita imagem.",
            alternative="Habilite um modelo com visão em Provedores.",
        )
    )

    # Ferramentas nativas: existe de verdade só o que está registrado.
    for capacidade, ferramenta in (
        (Capability.CALCULATION, "calcular"),
        (Capability.CURRENT_DATETIME, "agora"),
    ):
        presente = ferramenta in NATIVE_TOOLS
        situacao[capacidade] = Status(
            capability=capacidade,
            availability=Availability.AVAILABLE if presente else Availability.UNAVAILABLE,
            label=_ROTULOS_DISPONIVEIS[capacidade],
            reason="" if presente else f"A ferramenta '{ferramenta}' não está registrada.",
        )

    situacao[Capability.PERSISTENT_MEMORY] = Status(
        capability=Capability.PERSISTENT_MEMORY,
        availability=Availability.PLANNED,
        label=_ROTULOS_DISPONIVEIS[Capability.PERSISTENT_MEMORY],
        reason=(
            "O agente lembra da conversa atual, mas não guarda nada entre conversas diferentes."
        ),
        alternative="Dentro de uma conversa, o histórico já é considerado.",
        phase="F2",
    )

    for capacidade, (rotulo, motivo, alternativa) in _SEM_ADAPTADOR.items():
        situacao[capacidade] = Status(
            capability=capacidade,
            availability=Availability.UNAVAILABLE,
            label=rotulo,
            reason=motivo,
            alternative=alternativa,
        )

    for capacidade, (rotulo, motivo, alternativa, fase) in _PLANEJADAS.items():
        situacao[capacidade] = Status(
            capability=capacidade,
            availability=Availability.PLANNED,
            label=rotulo,
            reason=motivo,
            alternative=alternativa,
            phase=fase,
        )

    return situacao


def vocabulary() -> str:
    """Lista para o prompt da etapa de intenção, uma por linha."""
    return "\n".join(f"- {c.value}" for c in Capability)
