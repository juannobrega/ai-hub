"""Times — primeira entidade de catálogo, e o molde das próximas.

O padrão estabelecido aqui (filtro por workspace, slug único por workspace,
soft delete, auditoria em toda mutação) é o que agentes, bases, ferramentas,
workflows e rotinas vão repetir nas fases seguintes.
"""

from uuid import UUID

from fastapi import APIRouter, Query, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from ai_hub.api import errors
from ai_hub.api.deps import CurrentPrincipal, Db
from ai_hub.api.v1.schemas import Page, TeamCreate, TeamOut, TeamUpdate
from ai_hub.db.models import AuditLog, Membership, Team

router = APIRouter(prefix="/teams", tags=["times"])


def _to_out(team: Team, member_count: int) -> TeamOut:
    out = TeamOut.model_validate(team)
    out.member_count = member_count
    return out


async def _load(session: Db, principal: CurrentPrincipal, id_or_slug: str) -> Team:
    stmt = select(Team).where(
        Team.workspace_id == principal.workspace_id, Team.archived_at.is_(None)
    )
    try:
        stmt = stmt.where(Team.id == UUID(id_or_slug))
    except ValueError:
        stmt = stmt.where(Team.slug == id_or_slug)
    team = (await session.execute(stmt)).scalar_one_or_none()
    if team is None:
        raise errors.not_found("Time", id_or_slug)
    return team


@router.get("", response_model=Page[TeamOut], summary="Listar times")
async def list_teams(
    session: Db,
    principal: CurrentPrincipal,
    q: str | None = Query(default=None, description="Busca em nome e slug"),
    limit: int = Query(default=50, ge=1, le=200),
) -> Page[TeamOut]:
    counts = (
        select(Membership.team_id, func.count().label("n")).group_by(Membership.team_id).subquery()
    )
    stmt = (
        select(Team, func.coalesce(counts.c.n, 0))
        .outerjoin(counts, counts.c.team_id == Team.id)
        .where(Team.workspace_id == principal.workspace_id, Team.archived_at.is_(None))
        .order_by(Team.name)
        .limit(limit)
    )
    if q:
        pattern = f"%{q.lower()}%"
        stmt = stmt.where(func.lower(Team.name).like(pattern) | Team.slug.like(pattern))

    rows = (await session.execute(stmt)).all()
    return Page[TeamOut](data=[_to_out(t, n) for t, n in rows], total=len(rows))


@router.post("", response_model=TeamOut, status_code=status.HTTP_201_CREATED, summary="Criar time")
async def create_team(payload: TeamCreate, session: Db, principal: CurrentPrincipal) -> TeamOut:
    principal.require_role("platform", "builder")
    team = Team(
        workspace_id=principal.workspace_id,
        slug=payload.slug,
        name=payload.name,
        description=payload.description,
        contact_email=payload.contact_email,
    )
    session.add(team)
    try:
        await session.flush()
    except IntegrityError as exc:
        await session.rollback()
        raise errors.conflict(f"Já existe um time com o slug '{payload.slug}'.") from exc

    session.add(
        AuditLog(
            workspace_id=principal.workspace_id,
            actor_kind=principal.kind,
            actor_id=principal.user_id,
            action="team.create",
            resource_kind="team",
            resource_id=team.id,
            after={"slug": team.slug, "name": team.name},
        )
    )
    await session.commit()
    return _to_out(team, 0)


@router.get("/{id_or_slug}", response_model=TeamOut, summary="Detalhar time")
async def get_team(id_or_slug: str, session: Db, principal: CurrentPrincipal) -> TeamOut:
    team = await _load(session, principal, id_or_slug)
    n = (
        await session.execute(
            select(func.count()).select_from(Membership).where(Membership.team_id == team.id)
        )
    ).scalar_one()
    return _to_out(team, int(n))


@router.patch("/{id_or_slug}", response_model=TeamOut, summary="Atualizar time")
async def update_team(
    id_or_slug: str, payload: TeamUpdate, session: Db, principal: CurrentPrincipal
) -> TeamOut:
    principal.require_role("platform", "builder")
    team = await _load(session, principal, id_or_slug)
    before = {"name": team.name, "description": team.description}

    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(team, field, value)

    session.add(
        AuditLog(
            workspace_id=principal.workspace_id,
            actor_kind=principal.kind,
            actor_id=principal.user_id,
            action="team.update",
            resource_kind="team",
            resource_id=team.id,
            before=before,
            after=payload.model_dump(exclude_unset=True),
        )
    )
    await session.commit()
    return _to_out(team, 0)
