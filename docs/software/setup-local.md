# Ambiente local

> Primeiro documento de `software/` — existe porque o `docker-compose.yml` já existe.
> O resto desta pasta chega com o código, em F0.

## O que sobe

```
docker-compose.yml  →  postgres 17 · weaviate 1.40.8 · redis 7
```

Três serviços de estado. Os serviços da aplicação (`api`, `worker`, `scheduler`, `web`)
entram no mesmo arquivo em F0, quando o código existir.

Não há serviço de object storage: em desenvolvimento os arquivos brutos vão para o
filesystem (`STORAGE_BACKEND=local`) — ver
[ADR-0023](../planning/05-decisoes/adr.md#adr-0023) para o motivo, que é concreto.

## Subir

```bash
cp .env.example .env
# gere os segredos marcados com <...> no arquivo:
#   openssl rand -hex 24
docker compose up -d
docker compose ps
```

Variável obrigatória faltando falha no `docker compose config`, **antes** de subir meio
ambiente:

```
$ docker compose up -d
error while interpolating services.postgres.environment.POSTGRES_PASSWORD:
required variable POSTGRES_PASSWORD is missing a value: defina POSTGRES_PASSWORD no .env
```

## Verificar

```bash
# Postgres
docker exec ai-hub-postgres psql -U ai_hub -d ai_hub -tAc "select version();"

# Weaviate (401 sem chave é o comportamento correto)
curl -s -o /dev/null -w '%{http_code}\n' http://localhost:8088/v1/schema
curl -s -H "Authorization: Bearer $WEAVIATE_API_KEY" http://localhost:8088/v1/meta

# Redis
docker exec ai-hub-redis redis-cli ping
```

## Portas

| Serviço | Porta | Variável |
|---|---|---|
| Postgres | 5432 | `POSTGRES_PORT` |
| Weaviate HTTP | **8088** | `WEAVIATE_PORT` |
| Weaviate gRPC | 50051 | `WEAVIATE_GRPC_PORT` |
| Redis | 6379 | `REDIS_PORT` |

> **Por que Weaviate em 8088 e não 8080:** 8080 estava ocupada na máquina de
> desenvolvimento onde o compose foi validado. É a porta mais disputada que existe;
> o default menos conflitante poupa o primeiro `docker compose up` de todo mundo.
> A porta gRPC (50051) é obrigatória — o cliente Python v4 do Weaviate usa gRPC para
> batch e busca, e não só HTTP.

## Decisões embutidas no compose

Cada uma tem um porquê que não é óbvio lendo o arquivo:

| Configuração | Motivo |
|---|---|
| `DEFAULT_VECTORIZER_MODULE=none` | A aplicação sempre fornece os vetores. A escolha do modelo de embedding fica explícita e auditável, nunca implícita no banco ([ADR-0003](../planning/05-decisoes/adr.md#adr-0003)) |
| `AUTHENTICATION_ANONYMOUS_ACCESS_ENABLED=false` + API key | Weaviate sem autenticação é o default do tutorial e é inaceitável até em desenvolvimento — a porta fica publicada no host |
| `redis --maxmemory-policy noeviction` | Redis é fila de jobs. Preferimos falhar a escrita a descartar um run silenciosamente por pressão de memória |
| `redis --appendonly yes` | Reiniciar o container não pode perder jobs enfileirados |
| `postgres -c log_min_duration_statement=500ms` | É como vamos achar o índice faltando em `runs`/`spans` antes de virar problema de produção |
| Volumes nomeados, sem bind mount | Exigência do modelo de deploy do Coolify ([ADR-0022](../planning/05-decisoes/adr.md#adr-0022)) |
| `${VAR:?mensagem}` nas obrigatórias | Falha cedo e com mensagem útil, em vez de subir um ambiente meio configurado |
| `REDISCLI_AUTH` em vez de `redis-cli -a` | Evita o aviso de senha em linha de comando a cada healthcheck |

## Validação feita em 2026-12-01

O compose foi executado e verificado, não apenas escrito:

- ✅ Os três serviços sobem; Postgres (17.12) e Redis ficam `healthy`.
- ✅ Weaviate **1.40.8** responde `401` sem chave e `200` com chave — a combinação
  `AUTHENTICATION_APIKEY_*` + `AUTHORIZATION_ADMINLIST_*` funciona nesta versão.
- ✅ **O design de dados da [ADR-0002](../planning/05-decisoes/adr.md#adr-0002) foi
  validado de ponta a ponta:** coleção `Chunk` com `multiTenancyConfig` habilitado e
  `vectorizer: none`; tenant por KB; objetos inseridos com vetor próprio e `uuid5`
  determinístico; `PUT` do mesmo `uuid5` resultou em contagem **2** após 2 inserts +
  2 upserts (upsert idempotente, como especificado); busca `hybrid` com `alpha=0.5`
  retornou os resultados ordenados; leitura de tenant inexistente falhou sem vazar
  dado de outro tenant.

### Duas descobertas que valem para a implementação

1. **`tenant` vai no corpo do objeto, não na query string.** `POST /v1/objects` com
   `?tenant=x` retorna **422** em coleção multi-tenant; o campo tem de estar no JSON
   (`{"class": "...", "tenant": "kb-id", ...}`). Para `PUT`/`GET`/`DELETE` por id, aí
   sim é query string. Confundir os dois custa uma hora de depuração.
2. **`ENABLE_MODULES=""` não desabilita os módulos.** O `/v1/meta` da 1.40.8 continua
   listando todos os módulos generativos e de vetorização embutidos na imagem. É
   inofensivo — módulo sem chave de API e sem referência no schema fica inerte, e
   `DEFAULT_VECTORIZER_MODULE=none` continua valendo — mas a linha no compose não faz
   o que parece fazer. Mantida apenas para documentar a intenção.

## Derrubar

```bash
docker compose down          # mantém os dados
docker compose down -v       # apaga volumes (Postgres, Weaviate, Redis)
```

`down -v` é destrutivo e, depois de F2, significa perder as bases indexadas —
reindexáveis a partir do Postgres, mas só se o Postgres não foi apagado junto.
