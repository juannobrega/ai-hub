"""Regressão do log estruturado.

Estes testes existem porque a configuração do structlog quebrou de duas formas
distintas, e as duas eram silenciosas em desenvolvimento:
o factory sem `.name` derrubava worker e scheduler, e a materialização
antecipada fazia produção emitir log legível em vez de JSON.
"""

import json
from collections.abc import Iterator

import pytest

from ai_hub.config import get_settings


@pytest.fixture(autouse=True)
def _reset_settings_cache() -> Iterator[None]:
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def _emit_and_capture(capsys: pytest.CaptureFixture[str]) -> str:
    """Importa como um módulo real faria: logger criado ANTES de configurar."""
    import importlib

    import ai_hub.logging as logging_module

    importlib.reload(logging_module)

    log = logging_module.get_logger("modulo.de.teste")  # topo do módulo
    logging_module.configure_logging()  # só depois, no lifespan
    log.info("evento de teste", campo="valor")
    return capsys.readouterr().out


def test_producao_emite_json(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("APP_ENV", "production")
    out = _emit_and_capture(capsys)

    linha = next(line for line in out.splitlines() if line.startswith("{"))
    registro = json.loads(linha)
    assert registro["event"] == "evento de teste"
    assert registro["campo"] == "valor"
    assert registro["level"] == "info"
    assert registro["logger"] == "modulo.de.teste"
    assert "timestamp" in registro


def test_desenvolvimento_emite_texto_legivel(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("APP_ENV", "development")
    out = _emit_and_capture(capsys)

    assert "evento de teste" in out
    assert not out.strip().startswith("{")


def test_logger_funciona_em_qualquer_factory(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """add_logger_name precisa de um logger com `.name` — sem isso, estoura."""
    monkeypatch.setenv("APP_ENV", "production")
    out = _emit_and_capture(capsys)
    assert "modulo.de.teste" in out
