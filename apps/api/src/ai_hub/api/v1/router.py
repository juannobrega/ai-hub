"""Agregador das rotas da v1."""

from fastapi import APIRouter

from ai_hub.api.v1 import (
    agents,
    auth,
    creations,
    credentials,
    metrics,
    providers,
    runs,
    teams,
    workspace,
)

api_v1 = APIRouter(prefix="/v1")
api_v1.include_router(auth.router)
api_v1.include_router(workspace.router)
api_v1.include_router(teams.router)
api_v1.include_router(credentials.router)
api_v1.include_router(providers.router)
api_v1.include_router(agents.router)
api_v1.include_router(creations.router)
api_v1.include_router(runs.router)
api_v1.include_router(metrics.router)
