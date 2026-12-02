"""Acesso ao Weaviate via REST.

Usamos HTTP direto nesta fase: o que o F0 precisa é sonda de readiness. O
cliente Python v4 (com gRPC, usado para batch e busca) entra em F2, junto com
a ingestão — ver docs/planning/02-arquitetura/modelo-de-dados.md §3.13.
"""

import httpx

from ai_hub.config import get_settings

CHUNK_COLLECTION = "Chunk"


def _headers() -> dict[str, str]:
    key = get_settings().weaviate_api_key.get_secret_value()
    return {"Authorization": f"Bearer {key}"} if key else {}


async def ping_weaviate() -> tuple[bool, str | None]:
    settings = get_settings()
    url = f"{settings.weaviate_url}/v1/.well-known/ready"
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.get(url, headers=_headers())
        if resp.status_code == 200:
            return True, None
        return False, f"HTTP {resp.status_code}"
    except Exception as exc:  # noqa: BLE001 - sonda relata a falha, não a propaga
        return False, str(exc)[:200]


async def weaviate_meta() -> dict[str, object]:
    settings = get_settings()
    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.get(f"{settings.weaviate_url}/v1/meta", headers=_headers())
    resp.raise_for_status()
    data: dict[str, object] = resp.json()
    return data
