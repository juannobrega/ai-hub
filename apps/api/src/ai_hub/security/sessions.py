"""Sessão de navegador assinada.

Cookie httpOnly com payload assinado por HMAC-SHA256. Sem armazenamento de
sessão no servidor nesta fase; o OIDC de F1 substitui a emissão mas mantém
este formato de cookie.
"""

import base64
import hashlib
import hmac
import json
import time
from typing import Any

from ai_hub.config import get_settings

SESSION_COOKIE = "ai_hub_session"
SESSION_TTL_S = 60 * 60 * 12


def _sign(payload: bytes) -> bytes:
    key = get_settings().app_secret_key.get_secret_value().encode()
    return hmac.new(key, payload, hashlib.sha256).digest()


def _b64e(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def _b64d(data: str) -> bytes:
    return base64.urlsafe_b64decode(data + "=" * (-len(data) % 4))


def issue_session(user_id: str, *, ttl_s: int = SESSION_TTL_S) -> str:
    body = json.dumps(
        {"sub": user_id, "exp": int(time.time()) + ttl_s}, separators=(",", ":")
    ).encode()
    return f"{_b64e(body)}.{_b64e(_sign(body))}"


def read_session(token: str) -> dict[str, Any] | None:
    try:
        body_b64, sig_b64 = token.split(".", 1)
        body = _b64d(body_b64)
        if not hmac.compare_digest(_b64d(sig_b64), _sign(body)):
            return None
        claims: dict[str, Any] = json.loads(body)
    except (ValueError, TypeError, json.JSONDecodeError):
        return None
    if int(claims.get("exp", 0)) < time.time():
        return None
    return claims
