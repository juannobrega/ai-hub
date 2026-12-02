"""Erros normalizados de provedor.

O runtime decide retry e fallback a partir de `kind` e `retryable` — nunca
inspecionando exceção de SDK. É isso que permite trocar de provedor sem
reescrever a política de erro.
"""

from enum import StrEnum


class ProviderErrorKind(StrEnum):
    RATE_LIMITED = "rate_limited"
    OVERLOADED = "overloaded"
    TIMEOUT = "timeout"
    CONTEXT_LENGTH_EXCEEDED = "context_length_exceeded"
    CONTENT_FILTERED = "content_filtered"
    INVALID_REQUEST = "invalid_request"
    AUTH_FAILED = "auth_failed"
    MODEL_NOT_FOUND = "model_not_found"
    UPSTREAM_ERROR = "upstream_error"
    UNKNOWN = "unknown"


# Repetir uma chamada só faz sentido quando a causa é transitória. Erro
# determinístico retentado queima orçamento e atrasa a falha.
_RETRYABLE = frozenset(
    {
        ProviderErrorKind.RATE_LIMITED,
        ProviderErrorKind.OVERLOADED,
        ProviderErrorKind.TIMEOUT,
        ProviderErrorKind.UPSTREAM_ERROR,
    }
)


class ProviderError(Exception):
    def __init__(
        self,
        kind: ProviderErrorKind,
        message: str,
        *,
        provider: str,
        model_ref: str | None = None,
        status_code: int | None = None,
        retry_after_s: float | None = None,
    ) -> None:
        super().__init__(message)
        self.kind = kind
        self.message = message
        self.provider = provider
        self.model_ref = model_ref
        self.status_code = status_code
        self.retry_after_s = retry_after_s

    @property
    def retryable(self) -> bool:
        return self.kind in _RETRYABLE

    def __repr__(self) -> str:
        return (
            f"ProviderError(kind={self.kind}, provider={self.provider!r}, "
            f"model={self.model_ref!r}, status={self.status_code}, "
            f"retryable={self.retryable})"
        )
