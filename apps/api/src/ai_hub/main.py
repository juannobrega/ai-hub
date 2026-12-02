"""Entrypoint da API."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from ai_hub import __version__
from ai_hub.api.chat import router as chat_router
from ai_hub.api.errors import register_exception_handlers
from ai_hub.api.v1.health import router as health_router
from ai_hub.api.v1.router import api_v1
from ai_hub.clients.redis import close_redis
from ai_hub.config import get_settings
from ai_hub.db.session import dispose_engine
from ai_hub.logging import configure_logging, get_logger

log = get_logger(__name__)

DESCRIPTION = """
Plataforma para criar, conectar, orquestrar e operar agentes de IA.

Autenticação: `Authorization: Bearer <api_key>` para serviços, ou cookie de
sessão para a interface.
"""


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    configure_logging()
    settings = get_settings()
    log.info(
        "api iniciando",
        version=__version__,
        env=settings.app_env,
        postgres=f"{settings.postgres_host}:{settings.postgres_port}",
        redis=f"{settings.redis_host}:{settings.redis_port}",
        weaviate=settings.weaviate_url,
    )
    yield
    await close_redis()
    await dispose_engine()
    log.info("api encerrada")


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        description=DESCRIPTION,
        version=__version__,
        lifespan=lifespan,
        docs_url="/v1/docs",
        redoc_url=None,
        openapi_url="/v1/openapi.json",
    )

    # O frontend roda em outra origem em desenvolvimento; em produção o proxy
    # do Coolify serve os dois sob o mesmo domínio.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.app_base_url],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    register_exception_handlers(app)
    app.include_router(health_router)
    app.include_router(api_v1)
    # Superfície de consumo, fora de /v1 (ADR-0029).
    app.include_router(chat_router)
    return app


app = create_app()
