"""Login local e sessão.

Login por e-mail e senha é o mecanismo do F0. O OIDC entra em F1, quando o
provedor de identidade for definido (decisão pendente D-04); a tabela `users`
já suporta a troca sem migração, porque `password_hash` é nulável.
"""

from datetime import UTC, datetime

from fastapi import APIRouter, Response, status
from sqlalchemy import select

from ai_hub.api import errors
from ai_hub.api.deps import CurrentPrincipal, Db
from ai_hub.api.v1.schemas import LoginRequest, PasswordChange, PrincipalOut, UserOut
from ai_hub.config import get_settings
from ai_hub.db.models import AuditLog, User
from ai_hub.logging import get_logger
from ai_hub.security.passwords import hash_password, needs_rehash, verify_password
from ai_hub.security.sessions import SESSION_COOKIE, SESSION_TTL_S, issue_session

router = APIRouter(prefix="/auth", tags=["autenticação"])
log = get_logger(__name__)


@router.post("/login", response_model=UserOut, summary="Login local")
async def login(payload: LoginRequest, response: Response, session: Db) -> User:
    user = (
        await session.execute(select(User).where(User.email == payload.email))
    ).scalar_one_or_none()

    # Mensagem idêntica para e-mail inexistente e senha errada: não revelamos
    # quais e-mails existem.
    invalid = errors.unauthorized("E-mail ou senha inválidos.")
    if user is None or user.password_hash is None:
        raise invalid
    if not verify_password(payload.password, user.password_hash):
        raise invalid
    if not user.is_active:
        raise errors.forbidden("Este usuário está desativado.")

    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(payload.password)
    user.last_login_at = datetime.now(UTC)

    response.set_cookie(
        SESSION_COOKIE,
        issue_session(str(user.id)),
        max_age=SESSION_TTL_S,
        httponly=True,
        samesite="lax",
        secure=get_settings().is_production,
        path="/",
    )
    await session.commit()
    log.info("login", user_id=str(user.id), email=user.email)
    return user


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT, summary="Encerrar sessão")
async def logout(response: Response) -> None:
    response.delete_cookie(SESSION_COOKIE, path="/")


@router.post(
    "/password",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Trocar a própria senha",
)
async def change_password(
    payload: PasswordChange, principal: CurrentPrincipal, session: Db
) -> None:
    """Exige a senha atual: sessão roubada não deve conseguir trocar a senha."""
    if principal.kind != "user" or principal.user_id is None:
        raise errors.forbidden("Troca de senha exige sessão de usuário, não chave de API.")

    user = await session.get(User, principal.user_id)
    if user is None or user.password_hash is None:
        raise errors.forbidden("Este usuário não possui senha local.")
    if not verify_password(payload.current_password, user.password_hash):
        raise errors.unauthorized("Senha atual incorreta.")
    if payload.current_password == payload.new_password:
        raise errors.conflict("A nova senha é igual à atual.")

    user.password_hash = hash_password(payload.new_password)
    session.add(
        AuditLog(
            workspace_id=principal.workspace_id,
            actor_kind=principal.kind,
            actor_id=user.id,
            action="user.password_change",
            resource_kind="user",
            resource_id=user.id,
        )
    )
    await session.commit()
    log.info("senha alterada", user_id=str(user.id))


@router.get("/me", response_model=PrincipalOut, summary="Quem está autenticado")
async def me(principal: CurrentPrincipal, session: Db) -> PrincipalOut:
    user = await session.get(User, principal.user_id) if principal.user_id else None
    return PrincipalOut(
        kind=principal.kind,
        role=principal.role,
        workspace_id=principal.workspace_id,
        user=UserOut.model_validate(user) if user else None,
    )
