"""Erros no formato RFC 9457 (Problem Details).

O campo `type` é um identificador estável — integrações podem depender dele.
O `detail` é texto em pt-BR e pode mudar (ADR-0020).
"""

from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from ai_hub.logging import get_logger

log = get_logger(__name__)

_BASE = "https://ai-hub.local/errors"
CONTENT_TYPE = "application/problem+json"


class ProblemError(Exception):
    """Erro de domínio que já sabe como se apresentar na API."""

    def __init__(
        self,
        *,
        type_: str,
        title: str,
        status_code: int,
        detail: str,
        extra: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(detail)
        self.type_ = type_
        self.title = title
        self.status_code = status_code
        self.detail = detail
        self.extra = extra or {}

    def to_response(self, instance: str) -> JSONResponse:
        return _problem(
            type_=self.type_,
            title=self.title,
            status_code=self.status_code,
            detail=self.detail,
            instance=instance,
            extra=self.extra,
        )


def _problem(
    *,
    type_: str,
    title: str,
    status_code: int,
    detail: str,
    instance: str,
    extra: dict[str, Any] | None = None,
) -> JSONResponse:
    body: dict[str, Any] = {
        "type": f"{_BASE}/{type_}",
        "title": title,
        "status": status_code,
        "detail": detail,
        "instance": instance,
    }
    if extra:
        body.update(extra)
    return JSONResponse(body, status_code=status_code, media_type=CONTENT_TYPE)


# ─── Atalhos para os erros recorrentes ──────────────────────────────────────


def not_found(resource: str, identifier: str) -> ProblemError:
    return ProblemError(
        type_="not-found",
        title="Recurso não encontrado",
        status_code=status.HTTP_404_NOT_FOUND,
        detail=f"{resource} '{identifier}' não existe neste workspace.",
    )


def conflict(detail: str) -> ProblemError:
    return ProblemError(
        type_="conflict",
        title="Conflito",
        status_code=status.HTTP_409_CONFLICT,
        detail=detail,
    )


def unauthorized(detail: str = "Credencial ausente ou inválida.") -> ProblemError:
    return ProblemError(
        type_="unauthorized",
        title="Não autenticado",
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
    )


def forbidden(detail: str) -> ProblemError:
    return ProblemError(
        type_="forbidden",
        title="Sem permissão",
        status_code=status.HTTP_403_FORBIDDEN,
        detail=detail,
    )


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(ProblemError)
    async def _problem_handler(request: Request, exc: ProblemError) -> JSONResponse:
        return exc.to_response(request.url.path)

    @app.exception_handler(RequestValidationError)
    async def _validation_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
        errors = [
            {
                "field": ".".join(str(p) for p in err["loc"][1:]) or str(err["loc"][0]),
                "message": err["msg"],
                "type": err["type"],
            }
            for err in exc.errors()
        ]
        return _problem(
            type_="validation-failed",
            title="Dados inválidos",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Um ou mais campos não passaram na validação.",
            instance=request.url.path,
            extra={"errors": errors},
        )

    @app.exception_handler(StarletteHTTPException)
    async def _http_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        return _problem(
            type_=f"http-{exc.status_code}",
            title=str(exc.detail),
            status_code=exc.status_code,
            detail=str(exc.detail),
            instance=request.url.path,
        )

    @app.exception_handler(Exception)
    async def _unhandled(request: Request, exc: Exception) -> JSONResponse:
        log.exception("erro não tratado", path=request.url.path)
        return _problem(
            type_="internal-error",
            title="Erro interno",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Ocorreu um erro inesperado. O identificador do request está nos logs.",
            instance=request.url.path,
        )
