"""Chat dos agentes, em `/a/{url_path}` (ADR-0029).

Superfície de **consumo**, separada de `/v1/`, que é a API de gestão. Quem
abre um chat quer conversar com o agente; não precisa ver configuração, nem
ter permissão para alterá-la.

Usa sempre a **versão publicada**. O rascunho é do playground, que é outro
público: um consome, o outro desenvolve.
"""

import json
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, status
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from ai_hub.api import errors
from ai_hub.api.deps import CurrentPrincipal, Db
from ai_hub.api.v1.schemas import (
    ChatMessageOut,
    ChatRequest,
    ConversationDetail,
    ConversationOut,
    Page,
    PublicAgentOut,
)
from ai_hub.db.models import Agent, AgentVersion, ChatMessage, Conversation, Model
from ai_hub.db.session import get_sessionmaker
from ai_hub.logging import get_logger
from ai_hub.providers.base import Message, TextBlock
from ai_hub.runtime.agent import AgentRunner
from ai_hub.runtime.events import RunFailed, RunFinished
from ai_hub.runtime.tracing import RunRecorder

router = APIRouter(prefix="/a", tags=["chat"])
log = get_logger(__name__)

HISTORY_WINDOW = 20
"""Quantas mensagens anteriores vão ao modelo. Janela fixa em vez de histórico
inteiro: conversa longa estoura contexto e dilui a instrução — a sumarização
entra quando houver memória de verdade."""


async def _load_agent(session: Db, principal: CurrentPrincipal, url_path: str) -> Agent:
    agente = (
        await session.execute(
            select(Agent).where(
                Agent.workspace_id == principal.workspace_id,
                Agent.url_path == url_path,
                Agent.archived_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if agente is None:
        raise errors.not_found("Agente", url_path)
    return agente


async def _published_version(session: Db, agente: Agent) -> AgentVersion:
    if agente.current_version_id is None:
        raise errors.conflict(
            f"O agente '{agente.name}' ainda não foi publicado. "
            "Publique uma versão para que ele possa ser usado."
        )
    versao = await session.get(AgentVersion, agente.current_version_id)
    if versao is None:  # pragma: no cover - FK garante
        raise errors.conflict("A versão publicada não existe mais.")
    return versao


@router.get("/{url_path}", response_model=PublicAgentOut, summary="O agente")
async def get_agent(url_path: str, session: Db, principal: CurrentPrincipal) -> PublicAgentOut:
    agente = await _load_agent(session, principal, url_path)
    out = PublicAgentOut(
        slug=agente.slug,
        url_path=agente.url_path,
        name=agente.name,
        description=agente.description,
        lifecycle=agente.lifecycle,
    )
    if agente.current_version_id:
        versao = await session.get(AgentVersion, agente.current_version_id)
        if versao:
            out.tools = [str(b.get("tool")) for b in versao.tool_bindings]
            modelo = await session.get(Model, versao.model_id)
            out.model_ref = modelo.model_ref if modelo else None
    return out


@router.get(
    "/{url_path}/conversations",
    response_model=Page[ConversationOut],
    summary="Conversas com este agente",
)
async def list_conversations(
    url_path: str, session: Db, principal: CurrentPrincipal
) -> Page[ConversationOut]:
    agente = await _load_agent(session, principal, url_path)
    contagem = (
        select(ChatMessage.conversation_id, func.count().label("n"))
        .group_by(ChatMessage.conversation_id)
        .subquery()
    )
    linhas = (
        await session.execute(
            select(Conversation, func.coalesce(contagem.c.n, 0))
            .outerjoin(contagem, contagem.c.conversation_id == Conversation.id)
            .where(
                Conversation.agent_id == agente.id,
                Conversation.created_by == principal.user_id,
                Conversation.archived_at.is_(None),
            )
            .order_by(Conversation.last_activity_at.desc().nullslast())
            .limit(50)
        )
    ).all()

    data = []
    for conversa, n in linhas:
        out = ConversationOut.model_validate(conversa)
        out.message_count = int(n)
        data.append(out)
    return Page[ConversationOut](data=data, total=len(data))


@router.get(
    "/{url_path}/conversations/{conversation_id}",
    response_model=ConversationDetail,
    summary="Uma conversa, com as mensagens",
)
async def get_conversation(
    url_path: str,
    conversation_id: UUID,
    session: Db,
    principal: CurrentPrincipal,
) -> ConversationDetail:
    agente = await _load_agent(session, principal, url_path)
    conversa = (
        await session.execute(
            select(Conversation)
            .options(selectinload(Conversation.messages))
            .where(
                Conversation.id == conversation_id,
                Conversation.agent_id == agente.id,
                Conversation.workspace_id == principal.workspace_id,
            )
        )
    ).scalar_one_or_none()
    if conversa is None:
        raise errors.not_found("Conversa", str(conversation_id))

    detalhe = ConversationDetail.model_validate(conversa)
    detalhe.messages = [ChatMessageOut.model_validate(m) for m in conversa.messages]
    detalhe.message_count = len(detalhe.messages)
    return detalhe


@router.delete(
    "/{url_path}/conversations/{conversation_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Arquivar conversa",
)
async def archive_conversation(
    url_path: str,
    conversation_id: UUID,
    session: Db,
    principal: CurrentPrincipal,
) -> None:
    agente = await _load_agent(session, principal, url_path)
    conversa = await session.get(Conversation, conversation_id)
    if conversa is None or conversa.agent_id != agente.id:
        raise errors.not_found("Conversa", str(conversation_id))
    conversa.archived_at = datetime.now(UTC)
    await session.commit()


def _sse(payload: dict[str, object]) -> str:
    tipo = payload.get("type", "message")
    return f"event: {tipo}\ndata: {json.dumps(payload, ensure_ascii=False, default=str)}\n\n"


async def _chat_stream(
    agent_id: UUID,
    conversation_id: UUID,
    mensagem: str,
    workspace_id: UUID,
    user_id: UUID | None,
) -> AsyncIterator[str]:
    async with get_sessionmaker()() as session:
        agente = await session.get(Agent, agent_id)
        conversa = await session.get(Conversation, conversation_id)
        if agente is None or conversa is None:
            yield _sse({"type": "run_failed", "message": "conversa não encontrada"})
            return
        versao = (
            await session.get(AgentVersion, agente.current_version_id)
            if agente.current_version_id
            else None
        )
        if versao is None:
            yield _sse({"type": "run_failed", "message": "agente sem versão publicada"})
            return

        # Histórico como contexto, em janela fixa.
        anteriores = list(
            (
                await session.execute(
                    select(ChatMessage)
                    .where(ChatMessage.conversation_id == conversa.id)
                    .order_by(ChatMessage.seq.desc())
                    .limit(HISTORY_WINDOW)
                )
            ).scalars()
        )[::-1]

        historico: list[Message] = []
        for m in anteriores:
            texto = " ".join(
                str(b.get("text", "")) for b in m.content if b.get("type") == "text"
            ).strip()
            if texto:
                historico.append(
                    Message(
                        role="user" if m.role == "user" else "assistant",
                        content=[TextBlock(text=texto)],
                    )
                )

        proximo = (
            (
                await session.execute(
                    select(func.max(ChatMessage.seq)).where(
                        ChatMessage.conversation_id == conversa.id
                    )
                )
            ).scalar_one()
            or 0
        ) + 1

        session.add(
            ChatMessage(
                conversation_id=conversa.id,
                seq=proximo,
                role="user",
                content=[{"type": "text", "text": mensagem}],
            )
        )
        historico.append(Message.user(mensagem))
        if conversa.title is None:
            # Título a partir da primeira mensagem: lista de conversas sem
            # título é indistinguível depois da terceira.
            conversa.title = mensagem[:80] + ("…" if len(mensagem) > 80 else "")
        await session.flush()

        recorder = await RunRecorder.start(
            session,
            workspace_id=workspace_id,
            kind="agent",
            subject_kind="agent",
            subject_id=agente.id,
            subject_version=versao.version,
            trigger_source="chat",
            payload={"message": mensagem},
            actor_user_id=user_id,
            conversation_id=conversa.id,
        )
        await session.commit()

        runner = AgentRunner(session, agent=agente, version=versao, recorder=recorder)
        blocos: list[dict[str, object]] = []
        texto_final: list[str] = []
        final: RunFinished | RunFailed | None = None

        try:
            async for evento in runner.stream(historico):
                payload = evento.model_dump(mode="json")
                yield _sse(payload)
                if evento.type == "text_delta":
                    texto_final.append(evento.text)
                elif evento.type == "tool_finished":
                    blocos.append(payload)
                elif isinstance(evento, RunFinished | RunFailed):
                    final = evento

            texto = "".join(texto_final)
            conteudo: list[dict[str, object]] = [
                b for b in blocos if b.get("type") == "tool_finished"
            ]
            if texto:
                conteudo.append({"type": "text", "text": texto})
            elif isinstance(final, RunFailed):
                conteudo.append({"type": "error", "text": final.message})

            session.add(
                ChatMessage(
                    conversation_id=conversa.id,
                    run_id=recorder.run.id,
                    seq=proximo + 1,
                    role="assistant",
                    content=conteudo,
                    tokens_in=recorder.run.tokens_in,
                    tokens_out=recorder.run.tokens_out,
                    cost_usd=recorder.run.cost_usd,
                    model_ref=None,
                    used_fallback=recorder.run.used_fallback,
                )
            )
            conversa.last_activity_at = datetime.now(UTC)
            await session.commit()
        except Exception as exc:
            log.exception("chat estourou", agente=agente.slug)
            await session.rollback()
            yield _sse({"type": "run_failed", "message": str(exc)[:300]})


@router.post("/{url_path}/chat", summary="Conversar com o agente")
async def chat(
    url_path: str, payload: ChatRequest, session: Db, principal: CurrentPrincipal
) -> StreamingResponse:
    agente = await _load_agent(session, principal, url_path)
    await _published_version(session, agente)

    if payload.conversation_id is not None:
        conversa = await session.get(Conversation, payload.conversation_id)
        if conversa is None or conversa.agent_id != agente.id:
            raise errors.not_found("Conversa", str(payload.conversation_id))
    else:
        conversa = Conversation(
            workspace_id=principal.workspace_id,
            agent_id=agente.id,
            channel="chat",
            created_by=principal.user_id,
            last_activity_at=datetime.now(UTC),
        )
        session.add(conversa)
        await session.flush()
    conversa_id = conversa.id
    await session.commit()

    return StreamingResponse(
        _chat_stream(
            agente.id,
            conversa_id,
            payload.message,
            principal.workspace_id,
            principal.user_id,
        ),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            # A interface precisa saber em qual conversa escreveu.
            "X-Conversation-Id": str(conversa_id),
        },
    )
