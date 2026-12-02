"""Dependências de request: sessão de banco, principal autenticado, workspace."""

from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import Depends, Header, Request
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ai_hub.api import errors
from ai_hub.db.models import ApiKey, User, Workspace
from ai_hub.db.session import get_sessionmaker
from ai_hub.security.api_keys import parse_api_key, verify_api_key
from ai_hub.security.sessions import SESSION_COOKIE, read_session

DEFAULT_WORKSPACE_SLUG = "default"


async def db_session() -> AsyncIterator[AsyncSession]:
    """Sessão do request. **Não commita no teardown** — de propósito.

    O FastAPI executa o código após o `yield` *depois* de a resposta ir para o
    cliente. Commitar ali cria uma janela de leitura-após-escrita: o cliente
    recebe 201 e, se reler na hora, não encontra o que acabou de criar — a UI
    fica intermitente de um jeito que quase não se reproduz localmente.

    Por isso todo endpoint de escrita chama `session.commit()` explicitamente
    como último passo. Verboso, mas o erro de commit aparece onde dá para
    tratá-lo, e a resposta só sai depois de o dado estar durável.
    """
    async with get_sessionmaker()() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise


Db = Annotated[AsyncSession, Depends(db_session)]


@dataclass(frozen=True, slots=True)
class Principal:
    """Quem está chamando: uma pessoa (sessão) ou um serviço (API key)."""

    kind: Literal["user", "api_key"]
    user_id: UUID | None
    workspace_id: UUID
    email: str | None
    display_name: str | None
    role: str
    api_key_id: UUID | None = None

    def require_role(self, *allowed: str) -> None:
        if self.role not in allowed and self.role != "admin":
            raise errors.forbidden(
                f"Esta ação exige um dos papéis: {', '.join(allowed)}. Seu papel é '{self.role}'."
            )


async def _authenticate_api_key(session: AsyncSession, raw: str) -> Principal:
    parsed = parse_api_key(raw)
    if parsed is None:
        raise errors.unauthorized("Formato de chave de API inválido.")
    prefix, secret = parsed

    key = (
        await session.execute(select(ApiKey).where(ApiKey.prefix == prefix))
    ).scalar_one_or_none()
    if key is None or not verify_api_key(secret, key.key_hash):
        raise errors.unauthorized("Chave de API inválida.")
    now = datetime.now(UTC)
    if key.revoked_at is not None:
        raise errors.unauthorized("Esta chave de API foi revogada.")
    if key.expires_at is not None and key.expires_at < now:
        raise errors.unauthorized("Esta chave de API expirou.")

    role = "platform"
    if key.user_id is not None:
        user = await session.get(User, key.user_id)
        if user is not None and user.is_active:
            role = user.role

    # `last_used_at` é telemetria: vai em transação própria para não ser
    # desfeita quando o request é só leitura (e não commita nada).
    await _touch_api_key(key.id, now)

    return Principal(
        kind="api_key",
        user_id=key.user_id,
        workspace_id=key.workspace_id,
        email=None,
        display_name=key.name,
        role=role,
        api_key_id=key.id,
    )


async def _touch_api_key(key_id: UUID, when: datetime) -> None:
    async with get_sessionmaker()() as telemetry:
        await telemetry.execute(update(ApiKey).where(ApiKey.id == key_id).values(last_used_at=when))
        await telemetry.commit()


async def _authenticate_session(session: AsyncSession, token: str) -> Principal:
    claims = read_session(token)
    if claims is None:
        raise errors.unauthorized("Sessão inválida ou expirada.")
    user = await session.get(User, UUID(str(claims["sub"])))
    if user is None or not user.is_active:
        raise errors.unauthorized("Usuário inativo ou inexistente.")

    workspace = (
        await session.execute(select(Workspace).where(Workspace.slug == DEFAULT_WORKSPACE_SLUG))
    ).scalar_one_or_none()
    if workspace is None:
        raise errors.unauthorized("Workspace padrão não encontrado. Rode as migrações e o seed.")

    return Principal(
        kind="user",
        user_id=user.id,
        workspace_id=workspace.id,
        email=user.email,
        display_name=user.display_name,
        role=user.role,
    )


async def current_principal(
    request: Request,
    session: Db,
    authorization: Annotated[str | None, Header()] = None,
) -> Principal:
    if authorization and authorization.lower().startswith("bearer "):
        return await _authenticate_api_key(session, authorization[7:].strip())

    cookie = request.cookies.get(SESSION_COOKIE)
    if cookie:
        return await _authenticate_session(session, cookie)

    raise errors.unauthorized()


CurrentPrincipal = Annotated[Principal, Depends(current_principal)]
