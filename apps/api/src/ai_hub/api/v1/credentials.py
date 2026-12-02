"""Credenciais — referências a segredos, nunca os valores (ADR-0007).

Nenhum endpoint aqui retorna o valor de um segredo, e nenhum schema aceita um.
Cria-se informando *onde* o valor está; o Hub o lê em tempo de execução.
"""

from uuid import UUID

from fastapi import APIRouter, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from ai_hub.api import errors
from ai_hub.api.deps import CurrentPrincipal, Db
from ai_hub.api.v1.schemas import CredentialCreate, CredentialOut, Page
from ai_hub.db.models import AuditLog, Credential, Provider
from ai_hub.security.secrets import resolve_secret, resolver

router = APIRouter(prefix="/credentials", tags=["credenciais"])


def _resolvable(credential: Credential) -> bool:
    try:
        resolve_secret(credential.backend, credential.ref)
    except Exception:  # noqa: BLE001 - qualquer falha significa "não resolve"
        return False
    return True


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

    data = []
    for credential, used_by in rows:
        out = CredentialOut.model_validate(credential)
        out.used_by_providers = int(used_by)
        out.resolvable = _resolvable(credential)
        data.append(out)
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
            # Registra a REFERÊNCIA, nunca o valor.
            after={"slug": payload.slug, "backend": payload.backend, "ref": payload.ref},
        )
    )
    await session.commit()

    out = CredentialOut.model_validate(credential)
    out.resolvable = _resolvable(credential)
    return out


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
