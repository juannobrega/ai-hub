"""Agregador das rotas da v1."""

from fastapi import APIRouter

from ai_hub.api.v1 import auth, credentials, providers, teams, workspace

api_v1 = APIRouter(prefix="/v1")
api_v1.include_router(auth.router)
api_v1.include_router(workspace.router)
api_v1.include_router(teams.router)
api_v1.include_router(credentials.router)
api_v1.include_router(providers.router)
