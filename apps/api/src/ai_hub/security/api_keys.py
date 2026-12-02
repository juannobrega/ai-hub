"""Geração e verificação de chaves de API.

Formato: ``ahk_<env>_<prefixo:8>_<segredo:43>``

O prefixo é guardado em claro para localizar a linha sem varrer a tabela; o
segredo é guardado apenas como hash Argon2. A chave completa existe uma única
vez, na resposta da criação — nunca é recuperável depois.
"""

import secrets
from dataclasses import dataclass

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError

_hasher = PasswordHasher()
_PREFIX_LEN = 8


@dataclass(frozen=True, slots=True)
class GeneratedKey:
    full_key: str
    prefix: str
    key_hash: str


def generate_api_key(env: str = "live") -> GeneratedKey:
    prefix = secrets.token_hex(_PREFIX_LEN // 2)
    secret = secrets.token_urlsafe(32)
    full = f"ahk_{env}_{prefix}_{secret}"
    return GeneratedKey(full_key=full, prefix=prefix, key_hash=_hasher.hash(secret))


def parse_api_key(full_key: str) -> tuple[str, str] | None:
    """Devolve (prefixo, segredo) ou None se o formato não bater.

    O maxsplit=3 é essencial: `token_urlsafe` produz `_` e `-`, então um
    `split("_")` sem limite partiria o próprio segredo e invalidaria chaves
    legítimas de forma intermitente — bug difícil de reproduzir, porque só
    aparece quando o segredo sorteia um underscore.
    """
    parts = full_key.split("_", 3)
    if len(parts) != 4 or parts[0] != "ahk":
        return None
    _, _, prefix, secret = parts
    if len(prefix) != _PREFIX_LEN or not secret:
        return None
    return prefix, secret


def verify_api_key(secret: str, key_hash: str) -> bool:
    try:
        return _hasher.verify(key_hash, secret)
    except (VerifyMismatchError, InvalidHashError, ValueError):
        return False
