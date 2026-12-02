"""Workspace corrente e seus padrões.

Um único workspace na v1 (ADR-0017); o endpoint existe para que o frontend
leia os defaults herdados pelo wizard de criação de agente (ADR-0012) de uma
fonte só.
"""

from fastapi import APIRouter
from sqlalchemy import select

from ai_hub.api import errors
from ai_hub.api.deps import CurrentPrincipal, Db
from ai_hub.api.v1.schemas import (
    WorkspaceDefaults,
    WorkspaceOut,
    WorkspaceSettingsStored,
)
from ai_hub.config import get_settings
from ai_hub.db.models import Workspace

router = APIRouter(prefix="/workspace", tags=["workspace"])


@router.get("", response_model=WorkspaceOut, summary="Workspace corrente")
async def current_workspace(session: Db, principal: CurrentPrincipal) -> WorkspaceOut:
    ws = (
        await session.execute(select(Workspace).where(Workspace.id == principal.workspace_id))
    ).scalar_one_or_none()
    if ws is None:
        raise errors.not_found("Workspace", str(principal.workspace_id))

    s = get_settings()
    stored = WorkspaceSettingsStored.model_validate(ws.settings or {})
    return WorkspaceOut(
        id=ws.id,
        slug=ws.slug,
        name=ws.name,
        defaults=WorkspaceDefaults(
            max_iterations=stored.max_iterations or s.default_max_iterations,
            timeout_s=stored.timeout_s or s.default_timeout_s,
            max_cost_usd=stored.max_cost_usd or s.default_max_cost_usd,
        ),
    )
