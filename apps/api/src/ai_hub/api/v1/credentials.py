"""Credenciais (ADR-0007, emendada pela ADR-0025).

O segredo pode ser **digitado aqui** e guardado cifrado (AES-GCM, chave
derivada de `APP_SECRET_KEY`, que não vive no banco), ou pode ficar fora e só
a referência ser registrada.

Em nenhum dos casos a API devolve o valor: o que volta é `hint`, o suficiente
para conferir qual chave foi configurada.
"""

from uuid import UUID

from fastapi import APIRouter, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from ai_hub.api import errors
from ai_hub.api.deps import CurrentPrincipal, Db
from ai_hub.api.v1.schemas import (
    CredentialCreate,
    CredentialOut,
    CredentialUpdate,
    Page,
)
from ai_hub.db.models import AuditLog, Credential, Provider
from ai_hub.security.crypto import seal
from ai_hub.security.secrets import resolve_credential, resolver

router = APIRouter(prefix="/credentials", tags=["credenciais"])


def _resolve_state(credential: Credential) -> tuple[bool, str | None]:
    """Verifica se o valor pode ser lido agora, e por que não, se for o caso."""
    try:
        resolve_credential(credential)
    except Exception as exc:  # noqa: BLE001 - qualquer falha significa "não resolve"
        return False, str(exc)[:200]
    return True, None


def _to_out(credential: Credential, used_by: int = 0) -> CredentialOut:
    out = CredentialOut.model_validate(credential)
    out.used_by_providers = used_by
    out.resolvable, out.resolve_error = _resolve_state(credential)
    return out


def _apply_secret(credential: Credential, secret: str) -> None:
    sealed = seal(secret)
    credential.secret_ciphertext = sealed.ciphertext
    credential.secret_nonce = sealed.nonce
    credential.key_id = sealed.key_id
    credential.hint = sealed.hint
    credential.backend = "db"
    credential.ref = None


@router.get("", response_model=Page[CredentialOut], summary="Listar credenciais")
async def list_credentials(session: Db, principal: CurrentPrincipal) -> Page[CredentialOut]:
    principal.require_role("platform")
    counts = (
        select(Provider.credential_id, func.count().label("n"))
        .where(Provider.credential_id.isnot(None))
        .group_by(Provider.credential_id)
        .subquery()
    )
    rows = (
        await session.execute(
            select(Credential, func.coalesce(counts.c.n, 0))
            .outerjoin(counts, counts.c.credential_id == Credential.id)
            .where(Credential.workspace_id == principal.workspace_id)
            .order_by(Credential.slug)
        )
    ).all()

    data = [_to_out(credential, int(used_by)) for credential, used_by in rows]
    return Page[CredentialOut](data=data, total=len(data))


@router.post(
    "",
    response_model=CredentialOut,
    status_code=status.HTTP_201_CREATED,
    summary="Registrar credencial",
)
async def create_credential(
    payload: CredentialCreate, session: Db, principal: CurrentPrincipal
) -> CredentialOut:
    principal.require_role("platform")

    credential = Credential(
        workspace_id=principal.workspace_id,
        slug=payload.slug,
        name=payload.name,
        kind=payload.kind,
        backend=payload.backend,
        ref=payload.ref,
    )
    if payload.secret:
        _apply_secret(credential, payload.secret)
    session.add(credential)
    try:
        await session.flush()
    except IntegrityError as exc:
        await session.rollback()
        raise errors.conflict(f"Já existe uma credencial com o slug '{payload.slug}'.") from exc

    session.add(
        AuditLog(
            workspace_id=principal.workspace_id,
            actor_kind=principal.kind,
            actor_id=principal.user_id,
            action="credential.create",
            resource_kind="credential",
            resource_id=credential.id,
            # Registra metadados, nunca o valor nem o ciphertext.
            after={
                "slug": payload.slug,
                "backend": credential.backend,
                "ref": credential.ref,
                "hint": credential.hint,
            },
        )
    )
    await session.commit()

    return _to_out(credential)


@router.patch(
    "/{credential_id}",
    response_model=CredentialOut,
    summary="Atualizar ou rotacionar credencial",
)
async def update_credential(
    credential_id: UUID,
    payload: CredentialUpdate,
    session: Db,
    principal: CurrentPrincipal,
) -> CredentialOut:
    principal.require_role("platform")
    credential = await session.get(Credential, credential_id)
    if credential is None or credential.workspace_id != principal.workspace_id:
        raise errors.not_found("Credencial", str(credential_id))

    changes: dict[str, object] = {}
    if payload.name is not None:
        credential.name = payload.name
        changes["name"] = payload.name
    if payload.secret:
        _apply_secret(credential, payload.secret)
        changes["secret"] = "rotacionado"
        changes["hint"] = credential.hint
    elif payload.ref is not None:
        credential.ref = payload.ref
        changes["ref"] = payload.ref

    session.add(
        AuditLog(
            workspace_id=principal.workspace_id,
            actor_kind=principal.kind,
            actor_id=principal.user_id,
            action="credential.update",
            resource_kind="credential",
            resource_id=credential.id,
            after=changes,
        )
    )
    await session.commit()
    # O valor em cache precisa cair, senão a rotação não tem efeito.
    resolver.invalidate()
    await session.refresh(credential)
    return _to_out(credential)


@router.delete(
    "/{credential_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Remover credencial",
)
async def delete_credential(credential_id: UUID, session: Db, principal: CurrentPrincipal) -> None:
    principal.require_role("platform")
    credential = await session.get(Credential, credential_id)
    if credential is None or credential.workspace_id != principal.workspace_id:
        raise errors.not_found("Credencial", str(credential_id))

    in_use = (
        await session.execute(
            select(func.count())
            .select_from(Provider)
            .where(Provider.credential_id == credential_id)
        )
    ).scalar_one()
    if in_use:
        raise errors.conflict(
            f"Esta credencial é usada por {in_use} provedor(es). "
            "Troque a credencial deles antes de remover."
        )

    session.add(
        AuditLog(
            workspace_id=principal.workspace_id,
            actor_kind=principal.kind,
            actor_id=principal.user_id,
            action="credential.delete",
            resource_kind="credential",
            resource_id=credential_id,
            before={"slug": credential.slug, "backend": credential.backend},
        )
    )
    await session.delete(credential)
    await session.commit()
    resolver.invalidate()
