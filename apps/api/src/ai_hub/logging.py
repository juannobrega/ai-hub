"""Log estruturado.

Em desenvolvimento sai legível no terminal; em produção, JSON por linha — é o
que um agregador consegue parsear.

Duas armadilhas desta configuração, ambas descobertas na prática e cobertas por
teste em `tests/test_logging.py`:

1. **O factory precisa produzir um logger com `.name`.** O processador
   `add_logger_name` lê esse atributo; `PrintLoggerFactory` não o oferece e
   quebra em tempo de execução. Daí o `stdlib.LoggerFactory`.
2. **O logger tem de permanecer preguiçoso.** Módulos fazem
   `log = get_logger(__name__)` no topo, antes de `configure_logging()` rodar.
   Qualquer coisa que materialize a configuração nesse instante (um `.bind()`,
   por exemplo) congela o renderizador padrão — e aí produção emite log legível
   em vez de JSON, falha silenciosa que só aparece quando alguém tenta
   consultar o log.
"""

import logging
import sys

import structlog

from ai_hub.config import get_settings

# Bibliotecas que falam demais em nível INFO.
_NOISY = ("uvicorn.access", "sqlalchemy.engine.Engine", "httpx", "httpcore")


def configure_logging() -> None:
    settings = get_settings()
    level = getattr(logging, settings.log_level.upper(), logging.INFO)

    renderer: structlog.typing.Processor = (
        structlog.processors.JSONRenderer()
        if settings.is_production
        else structlog.dev.ConsoleRenderer(colors=not settings.is_production)
    )

    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.stdlib.filter_by_level,
            structlog.stdlib.add_log_level,
            structlog.stdlib.add_logger_name,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            structlog.processors.StackInfoRenderer(),
            structlog.processors.format_exc_info,
            structlog.processors.UnicodeDecoder(),
            renderer,
        ],
        wrapper_class=structlog.stdlib.BoundLogger,
        logger_factory=structlog.stdlib.LoggerFactory(),
        cache_logger_on_first_use=True,
    )

    # O handler só imprime a mensagem: a formatação inteira é do structlog.
    logging.basicConfig(format="%(message)s", stream=sys.stdout, level=level, force=True)
    for noisy in _NOISY:
        logging.getLogger(noisy).setLevel(max(level, logging.WARNING))


def get_logger(name: str) -> structlog.stdlib.BoundLogger:
    """Devolve um proxy preguiçoso; a configuração resolve no primeiro uso."""
    return structlog.get_logger(name)  # type: ignore[no-any-return]
