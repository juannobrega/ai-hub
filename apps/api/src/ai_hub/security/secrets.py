"""Resolução de segredos (ADR-0007, emendada pela ADR-0025).

Dois modos:

- `db`: o valor foi digitado na interface e está no banco, cifrado com AES-GCM
  por chave derivada de `APP_SECRET_KEY` (ver `crypto.py`). É o padrão.
- `env`/`vault`/...: só a referência está no banco; o valor vem de fora.

Em ambos, duas responsabilidades se mantêm:

1. **Resolver** com cache de TTL curto.
2. **Registrar** todo valor resolvido para que o serializador de spans e o
   logger o substituam por `***`. Sem isso, basta um payload de ferramenta
   aparecer no trace para a credencial vazar na UI.
"""

import os
import time
from dataclasses import dataclass
from threading import Lock

from ai_hub.logging import get_logger

log = get_logger(__name__)

CACHE_TTL_S = 300
REDACTED = "***"
_MIN_REDACT_LEN = 8
"""Valor curto não entra na lista de redação: trocar "abc" por *** em todo log
produziria ruído e poderia mascarar texto legítimo."""


class SecretNotFoundError(Exception):
    pass


class SecretBackendUnsupportedError(Exception):
    pass


@dataclass(frozen=True, slots=True)
class SecretRef:
    backend: str
    ref: str


class SecretRegistry:
    """Valores conhecidos do processo, para redação."""

    def __init__(self) -> None:
        self._values: set[str] = set()
        self._lock = Lock()

    def remember(self, value: str) -> None:
        if value and len(value) >= _MIN_REDACT_LEN:
            with self._lock:
                self._values.add(value)

    def redact(self, text: str) -> str:
        if not text:
            return text
        with self._lock:
            values = sorted(self._values, key=len, reverse=True)
        for value in values:
            text = text.replace(value, REDACTED)
        return text

    def redact_obj(self, obj: object) -> object:
        """Percorre dict/list/str — é o que os payloads de span realmente são."""
        match obj:
            case str():
                return self.redact(obj)
            case dict():
                return {k: self.redact_obj(v) for k, v in obj.items()}
            case list():
                return [self.redact_obj(v) for v in obj]
            case tuple():
                return tuple(self.redact_obj(v) for v in obj)
            case _:
                return obj

    def __len__(self) -> int:
        with self._lock:
            return len(self._values)


registry = SecretRegistry()


class SecretResolver:
    def __init__(self, *, ttl_s: int = CACHE_TTL_S) -> None:
        self._cache: dict[SecretRef, tuple[str, float]] = {}
        self._ttl = ttl_s
        self._lock = Lock()

    def resolve(self, ref: SecretRef) -> str:
        now = time.monotonic()
        with self._lock:
            cached = self._cache.get(ref)
            if cached is not None and cached[1] > now:
                return cached[0]

        value = self._fetch(ref)
        registry.remember(value)
        with self._lock:
            self._cache[ref] = (value, now + self._ttl)
        return value

    def _fetch(self, ref: SecretRef) -> str:
        match ref.backend:
            case "env":
                value = os.environ.get(ref.ref, "")
                if not value:
                    raise SecretNotFoundError(
                        f"Variável de ambiente '{ref.ref}' está vazia ou ausente."
                    )
                return value
            case "db":
                # Não chega aqui: credencial de banco é resolvida com a linha
                # em mão, por `resolve_credential`.
                raise SecretBackendUnsupportedError(
                    "Credencial de banco precisa ser resolvida com a linha "
                    "carregada; use resolve_credential()."
                )
            case "vault" | "aws_sm" | "gcp_sm":
                # Entram quando a hospedagem for definida (pendência D-03).
                raise SecretBackendUnsupportedError(
                    f"Backend de segredo '{ref.backend}' ainda não implementado."
                )
            case _:
                raise SecretBackendUnsupportedError(
                    f"Backend de segredo desconhecido: '{ref.backend}'."
                )

    def invalidate(self, ref: SecretRef | None = None) -> None:
        with self._lock:
            if ref is None:
                self._cache.clear()
            else:
                self._cache.pop(ref, None)


resolver = SecretResolver()


def resolve_secret(backend: str, ref: str) -> str:
    return resolver.resolve(SecretRef(backend=backend, ref=ref))


def resolve_credential(credential: object) -> str:
    """Resolve uma linha de `credentials`, seja cifrada no banco ou externa.

    Recebe `object` em vez do modelo para não criar dependência de `db` dentro
    de `security` — a camada de segurança não deve conhecer o ORM.
    """
    from ai_hub.security.crypto import DecryptionError, unseal

    backend = getattr(credential, "backend", "")
    if backend == "db":
        ciphertext = getattr(credential, "secret_ciphertext", None)
        nonce = getattr(credential, "secret_nonce", None)
        if not ciphertext or not nonce:
            raise SecretNotFoundError(
                f"A credencial '{getattr(credential, 'slug', '?')}' está marcada "
                "como guardada no banco, mas não tem valor. Reconfigure-a."
            )
        try:
            value = unseal(ciphertext, nonce, getattr(credential, "key_id", "") or "")
        except DecryptionError as exc:
            raise SecretNotFoundError(str(exc)) from exc
        registry.remember(value)
        return value

    ref = getattr(credential, "ref", None)
    if not ref:
        raise SecretNotFoundError(
            f"A credencial '{getattr(credential, 'slug', '?')}' usa backend "
            f"'{backend}' mas não tem referência configurada."
        )
    return resolve_secret(backend, ref)


__all__ = [
    "REDACTED",
    "SecretBackendUnsupportedError",
    "SecretNotFoundError",
    "SecretRef",
    "SecretRegistry",
    "SecretResolver",
    "registry",
    "resolve_credential",
    "resolve_secret",
    "resolver",
]
