# AI Hub — atalhos de desenvolvimento.
# Tudo roda em Docker: não há dependência de Python ou Node no host.

.DEFAULT_GOAL := help
DC := docker compose

.PHONY: help
help: ## Lista os comandos
	@grep -hE '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) \
	 | awk 'BEGIN{FS=":.*?## "}{printf "  \033[36m%-16s\033[0m %s\n", $$1, $$2}'

# ─── Ambiente ────────────────────────────────────────────────────────────────

.PHONY: env
env: ## Cria o .env a partir do exemplo, com segredos aleatórios
	@test ! -f .env || { echo ".env já existe — remova-o antes de recriar."; exit 1; }
	@python3 -c 'import pathlib,secrets;\
g={k:secrets.token_hex(n) for k,n in (("POSTGRES_PASSWORD",24),("WEAVIATE_API_KEY",24),("REDIS_PASSWORD",24),("APP_SECRET_KEY",32))};\
t=pathlib.Path(".env.example").read_text();\
pathlib.Path(".env").write_text("\n".join(f"{k}={g[k]}" if (k:=l.split("=")[0]) in g else l for l in t.splitlines())+"\n")'
	@echo "✓ .env criado com segredos aleatórios"

.PHONY: up
up: ## Sobe tudo (infra + aplicação)
	$(DC) up -d
	@echo "  api  → http://localhost:8000/v1/docs"
	@echo "  web  → http://localhost:3000"

.PHONY: down
down: ## Para tudo, preservando os dados
	$(DC) down

.PHONY: reset
reset: ## Para tudo e APAGA os volumes (destrutivo)
	$(DC) down -v

.PHONY: build
build: ## Reconstrói as imagens
	$(DC) build

.PHONY: ps
ps: ## Status dos serviços
	@$(DC) ps --format "table {{.Service}}\t{{.Status}}"

.PHONY: logs
logs: ## Acompanha os logs (make logs s=api)
	$(DC) logs -f $(s)

# ─── Banco ───────────────────────────────────────────────────────────────────

.PHONY: migrate
migrate: ## Aplica as migrações
	$(DC) run --rm migrate

.PHONY: migration
migration: ## Gera migração a partir dos modelos (make migration m="descrição")
	@test -n "$(m)" || { echo 'informe a mensagem: make migration m="descrição"'; exit 1; }
	$(DC) exec api alembic revision --autogenerate -m "$(m)"

.PHONY: downgrade
downgrade: ## Reverte a última migração
	$(DC) exec api alembic downgrade -1

.PHONY: psql
psql: ## Abre o psql
	$(DC) exec postgres psql -U ai_hub -d ai_hub

.PHONY: seed
seed: ## Cria workspace, time e usuário admin
	$(DC) exec api ai-hub seed

.PHONY: api-key
api-key: ## Emite uma chave de API (make api-key name=minha-chave)
	$(DC) exec api ai-hub create-api-key --name "$(or $(name),dev)"

# ─── Qualidade ───────────────────────────────────────────────────────────────

.PHONY: check
check: ## Verifica conectividade com as dependências
	$(DC) exec api ai-hub check

.PHONY: test
test: ## Roda os testes do backend e do frontend
	$(DC) exec api pytest -q
	$(DC) exec web npx vitest run

.PHONY: lint
lint: ## ruff + mypy (backend) e tsc (frontend)
	$(DC) exec api ruff check src tests
	$(DC) exec api ruff format --check src tests
	$(DC) exec api mypy src
	$(DC) exec web npx tsc -b --noEmit

.PHONY: fmt
fmt: ## Formata o backend
	$(DC) exec api ruff check --fix src tests
	$(DC) exec api ruff format src tests

.PHONY: verify
verify: lint test check ## Tudo: lint, testes e conectividade

.PHONY: build-prod
build-prod: ## Constrói as imagens de produção (as que o Coolify usa)
	docker build --target prod -t ai-hub-api:prod ./apps/api
	docker build --target prod -t ai-hub-web:prod ./web
