"""Resolução de segredos por referência (ADR-0007).

O banco guarda `{backend, ref}`; o valor vive fora. Duas responsabilidades:

1. **Resolver** a referência no backend configurado, com cache de TTL curto.
2. **Registrar** todo valor resolvido para que o serializador de spans e o
   logger possam substituí-lo por `***`. Sem isso, basta um payload de
   ferramenta aparecer no trace para a credencial vazar na UI.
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


__all__ = [
    "REDACTED",
    "SecretBackendUnsupportedError",
    "SecretNotFoundError",
    "SecretRef",
    "SecretRegistry",
    "SecretResolver",
    "registry",
    "resolve_secret",
    "resolver",
]
