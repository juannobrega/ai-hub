"""Cliente Redis compartilhado (fila Arq, cache, barramento de eventos)."""

from redis.asyncio import Redis, from_url

from ai_hub.config import get_settings

_client: Redis | None = None


def get_redis() -> Redis:
    global _client
    if _client is None:
        # `from_url` não traz anotações na redis-py; o retorno é Redis.
        _client = from_url(  # type: ignore[no-untyped-call]
            get_settings().redis_url,
            encoding="utf-8",
            decode_responses=True,
            socket_connect_timeout=5,
            socket_timeout=5,
            health_check_interval=30,
        )
    return _client


async def ping_redis() -> tuple[bool, str | None]:
    try:
        await get_redis().ping()
        return True, None
    except Exception as exc:  # noqa: BLE001 - sonda relata a falha, não a propaga
        return False, str(exc)[:200]


async def close_redis() -> None:
    global _client
    if _client is not None:
        await _client.aclose()
    _client = None
