# ─── Base: dependências do sistema e uv ──────────────────────────────────────
FROM python:3.13-slim-bookworm AS base

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    UV_LINK_MODE=copy \
    UV_COMPILE_BYTECODE=1 \
    VIRTUAL_ENV=/opt/venv \
    PATH="/opt/venv/bin:/root/.local/bin:$PATH"

RUN apt-get update \
 && apt-get install -y --no-install-recommends build-essential curl libpq5 \
 && rm -rf /var/lib/apt/lists/* \
 && pip install --no-cache-dir uv \
 && uv venv /opt/venv

WORKDIR /app

# ─── Dependências: camada separada, invalidada só por pyproject ──────────────
FROM base AS deps
COPY pyproject.toml ./
RUN uv pip install --no-cache -r pyproject.toml

# ─── Dev: hot reload, com o código montado por volume ────────────────────────
FROM deps AS dev
ENV PYTHONPATH=/app/src
COPY . .
# Instalação editável com o extra `dev`: uma única fonte de verdade para as
# ferramentas de desenvolvimento (antes a lista estava duplicada aqui e no
# pyproject, e divergiu). Editável mantém o hot reload, já que o código real
# vem do volume montado em /app/src, e cria o console script `ai-hub` no PATH.
RUN uv pip install --no-cache -e ".[dev]"
EXPOSE 8000
CMD ["uvicorn", "ai_hub.main:app", "--host", "0.0.0.0", "--port", "8000", \
     "--reload", "--reload-dir", "/app/src"]

# ─── Prod: pacote instalado, usuário sem privilégio ──────────────────────────
FROM deps AS prod
COPY . .
RUN uv pip install --no-cache --no-deps . \
 && groupadd -r aihub && useradd -r -g aihub -d /app aihub \
 && mkdir -p /var/lib/ai-hub/objects \
 && chown -R aihub:aihub /app /var/lib/ai-hub
USER aihub
EXPOSE 8000
CMD ["uvicorn", "ai_hub.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "2"]
