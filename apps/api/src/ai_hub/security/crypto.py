"""Cifragem de segredos guardados no banco (ADR-0025).

A chave de cifragem **não** vive no banco: é derivada de `APP_SECRET_KEY` por
HKDF-SHA256. Isso mantém a propriedade que importa — um dump do Postgres, por
si só, não revela nenhuma credencial.

Cada registro guarda `key_id`, a impressão digital da chave que o cifrou. Com
isso, trocar `APP_SECRET_KEY` produz um erro claro ("cifrado com outra chave")
em vez de bytes sem sentido, e uma futura rotação sabe o que precisa recifrar.
"""

import hashlib
import os
from dataclasses import dataclass

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.hashes import SHA256
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from ai_hub.config import get_settings

_INFO = b"ai-hub/credential-encryption/v1"
_NONCE_BYTES = 12
HINT_VISIBLE = 4
"""Quantos caracteres finais do segredo ficam visíveis. Suficiente para a
pessoa confirmar *qual* chave configurou, insuficiente para usá-la."""


class DecryptionError(Exception):
    """Segredo ilegível: chave trocada, ou registro corrompido."""


@dataclass(frozen=True, slots=True)
class Sealed:
    ciphertext: bytes
    nonce: bytes
    key_id: str
    hint: str


def _derive_key() -> bytes:
    secret = get_settings().app_secret_key.get_secret_value().encode()
    return HKDF(algorithm=SHA256(), length=32, salt=None, info=_INFO).derive(secret)


def current_key_id() -> str:
    return hashlib.sha256(_derive_key()).hexdigest()[:16]


def make_hint(secret: str) -> str:
    """Dica exibível: prefixo reconhecível + últimos caracteres."""
    if len(secret) <= HINT_VISIBLE * 2:
        return "•" * len(secret)
    prefix = secret[:7] if secret[:3] in ("sk-", "ahk") else ""
    return f"{prefix}…{secret[-HINT_VISIBLE:]}"


def seal(secret: str) -> Sealed:
    if not secret:
        raise ValueError("segredo vazio")
    key = _derive_key()
    nonce = os.urandom(_NONCE_BYTES)
    ciphertext = AESGCM(key).encrypt(nonce, secret.encode(), None)
    return Sealed(
        ciphertext=ciphertext,
        nonce=nonce,
        key_id=hashlib.sha256(key).hexdigest()[:16],
        hint=make_hint(secret),
    )


def unseal(ciphertext: bytes, nonce: bytes, key_id: str) -> str:
    key = _derive_key()
    actual = hashlib.sha256(key).hexdigest()[:16]
    if key_id and key_id != actual:
        raise DecryptionError(
            "Este segredo foi cifrado com outra APP_SECRET_KEY "
            f"(registro: {key_id}, atual: {actual}). "
            "Reconfigure a credencial ou restaure a chave anterior."
        )
    try:
        return AESGCM(key).decrypt(nonce, ciphertext, None).decode()
    except InvalidTag as exc:
        raise DecryptionError(
            "Não foi possível decifrar o segredo: registro corrompido ou chave incorreta."
        ) from exc


__all__ = [
    "DecryptionError",
    "Sealed",
    "current_key_id",
    "make_hint",
    "seal",
    "unseal",
]
