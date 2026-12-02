"""Sondas de saúde.

`/healthz` responde sem tocar em dependência — é liveness.
`/readyz` verifica Postgres, Redis e Weaviate — é readiness, e é o que o
Coolify usa para decidir se a implantação deu certo (ADR-0022).
"""

import asyncio
from typing import Any, Literal

from fastapi import APIRouter, Response, status
from sqlalchemy import text

from ai_hub import __version__
from ai_hub.clients.redis import ping_redis
from ai_hub.clients.weaviate import ping_weaviate
from ai_hub.db.session import get_sessionmaker
from ai_hub.logging import get_logger

router = APIRouter(tags=["saúde"])
log = get_logger(__name__)


async def _check_postgres() -> tuple[bool, str | None]:
    try:
        async with get_sessionmaker()() as session:
            await session.execute(text("select 1"))
        return True, None
    except Exception as exc:  # noqa: BLE001 - sonda relata a falha, não a propaga
        return False, str(exc)[:200]


@router.get("/healthz", summary="Liveness")
async def healthz() -> dict[str, str]:
    return {"status": "ok", "version": __version__}


@router.get("/readyz", summary="Readiness")
async def readyz(response: Response) -> dict[str, Any]:
    pg, rd, wv = await asyncio.gather(
        _check_postgres(), ping_redis(), ping_weaviate(), return_exceptions=False
    )
    checks: dict[str, dict[str, Any]] = {
        "postgres": {"ok": pg[0], "error": pg[1]},
        "redis": {"ok": rd[0], "error": rd[1]},
        "weaviate": {"ok": wv[0], "error": wv[1]},
    }
    overall: Literal["ok", "degraded"] = (
        "ok" if all(c["ok"] for c in checks.values()) else "degraded"
    )
    if overall != "ok":
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return {"status": overall, "version": __version__, "checks": checks}
