# Ambiente local

Tudo roda em Docker: **não há dependência de Python ou Node no host**.

```
docker-compose.yml
├── infra   postgres 17 · weaviate 1.40.8 · redis 7
└── app     migrate · api · worker · scheduler · web
```

## Subir

```bash
make env     # cria o .env com segredos aleatórios
make up      # sobe tudo
make seed    # cria workspace, time e usuário admin
```

- **web** → http://localhost:3000
- **api** → http://localhost:8000/v1/docs

`make seed` sem `--password` gera e exibe uma senha uma única vez. Para definir:

```bash
docker compose exec api ai-hub seed --email voce@empresa.com --password '...'
```

`make help` lista todos os comandos.

## Como os serviços se encaixam

| Serviço | Papel | Observação |
|---|---|---|
| `migrate` | Aplica as migrações e **sai** | A `api` só inicia depois que isto conclui com sucesso (`service_completed_successfully`) — evita o clássico "tabela não existe" na primeira subida |
| `api` | FastAPI | Hot reload: `./apps/api/src` montado por volume |
| `worker` | Arq | Fila escolhida por `WORKER_QUEUE`; uma réplica por fila |
| `scheduler` | Varredura de rotinas | **Singleton** por `pg_advisory_lock` ([ADR-0015](../planning/05-decisoes/adr.md#adr-0015)). Não escale além de 1: réplicas extras ficam em espera, não dividem trabalho |
| `web` | Next.js | Hot reload por volume, montado diretório a diretório para preservar o `node_modules` da imagem |

Apenas o serviço `api` declara `build:`; `migrate`, `worker` e `scheduler`
reutilizam a mesma imagem (`ai-hub-api:dev`). Quatro serviços construindo a
mesma tag em paralelo disputam o nome e o build falha.

Não há serviço de object storage: em desenvolvimento os arquivos brutos vão
para um volume de filesystem — ver [ADR-0023](../planning/05-decisoes/adr.md#adr-0023),
cujo motivo é concreto.

## Portas

| Serviço | Porta | Variável |
|---|---|---|
| web | 3000 | `WEB_PORT` |
| api | 8000 | `API_PORT` |
| Postgres | 5432 | `POSTGRES_PORT` |
| Weaviate HTTP | **8088** | `WEAVIATE_PORT` |
| Weaviate gRPC | 50051 | `WEAVIATE_GRPC_PORT` |
| Redis | 6379 | `REDIS_PORT` |

> **Weaviate em 8088, não 8080:** 8080 estava ocupada na máquina onde o compose
> foi validado. É a porta mais disputada que existe. A gRPC (50051) é
> obrigatória — o cliente Python v4 do Weaviate a usa para batch e busca.

> **`NEXT_PUBLIC_API_URL` é `http://localhost:8000`, não `http://api:8000`.**
> Quem faz essa chamada é o navegador, que roda no host e não resolve nomes da
> rede do Docker.

## Qualidade

```bash
make test      # pytest no container da api
make lint      # ruff + mypy (backend) e tsc (frontend)
make fmt       # formata o backend
make verify    # tudo acima + conectividade com as dependências
```

## Migrações

```bash
make migrate                        # aplica
make migration m="adiciona agentes" # gera a partir dos modelos
make downgrade                      # reverte a última
```

A convenção de nomes de constraint está fixada em `db/base.py`. Sem ela, o nome
gerado pelo Postgres varia e cada `--autogenerate` produz um diff espúrio.

## Decisões embutidas no compose

| Configuração | Motivo |
|---|---|
| `DEFAULT_VECTORIZER_MODULE=none` | A aplicação sempre fornece os vetores: a escolha do modelo de embedding fica explícita e auditável ([ADR-0003](../planning/05-decisoes/adr.md#adr-0003)) |
| Weaviate com API key, sem acesso anônimo | Weaviate sem auth é o default do tutorial e é inaceitável mesmo em dev — a porta fica publicada no host |
| `redis --maxmemory-policy noeviction` | Redis é fila de jobs: preferimos falhar a escrita a descartar um run em silêncio |
| `redis --appendonly yes` | Reiniciar o container não pode perder jobs enfileirados |
| `postgres -c log_min_duration_statement=500ms` | É como vamos achar o índice faltando em `runs`/`spans` antes de virar problema de produção |
| Volumes nomeados, sem bind mount de dados | Exigência do modelo de deploy do Coolify ([ADR-0022](../planning/05-decisoes/adr.md#adr-0022)) |
| `${VAR:?mensagem}` nas obrigatórias | Falha no `docker compose config`, antes de subir meio ambiente |
| `REDISCLI_AUTH` em vez de `redis-cli -a` | Evita o aviso de senha em linha de comando a cada healthcheck |

## Imagens de produção

Mesmos Dockerfiles, target `prod`:

```bash
make build-prod
```

Diferenças em relação a `dev`: pacote instalado (não editável), sem ferramentas
de desenvolvimento, processo com usuário sem privilégio (`aihub` / `nextjs`),
`uvicorn --workers 2`, Next.js em `output: standalone`, e **log em JSON por
linha** em vez de legível.

## Validação executada

### 2026-12-01 — infraestrutura

- Os três serviços de estado sobem; Postgres (17.12) e Redis ficam `healthy`.
- Weaviate **1.40.8** responde `401` sem chave e `200` com chave: a combinação
  `AUTHENTICATION_APIKEY_*` + `AUTHORIZATION_ADMINLIST_*` funciona nesta versão.
- **O design de dados da [ADR-0002](../planning/05-decisoes/adr.md#adr-0002) foi
  validado de ponta a ponta:** coleção `Chunk` multi-tenant com
  `vectorizer: none`; tenant por KB; objetos inseridos com vetor próprio e
  `uuid5` determinístico; contagem **2** após 2 inserts + 2 upserts (upsert
  idempotente); busca `hybrid` com `alpha=0.5` ordenada; leitura de tenant
  inexistente falhou sem vazar dado de outro tenant.

### 2026-12-02 — aplicação (F0)

- `docker compose up` em ambiente limpo: migrações aplicam, api fica `healthy`,
  scheduler **assume liderança**, worker conecta na fila.
- `/readyz` verde nas três dependências.
- **18 verificações de API** ponta a ponta: login local, sessão por cookie,
  autenticação por chave de API, CRUD de times, e os erros 401/404/409/422 no
  formato Problem Details.
- **Job enfileirado e executado**: `ping` → `pong`, com o span no log do worker.
- **Trilha de auditoria** gravando `team.create` e `team.update` com o ator.
- **Migrações revertem e reaplicam** (`downgrade base` → `upgrade head`), e o
  `--autogenerate` em seguida **não detecta divergência** — a migração escrita à
  mão corresponde exatamente aos modelos.
- `ruff`, `ruff format`, `mypy --strict` e `tsc --noEmit` limpos; 16 testes.
- Imagens `prod` constroem, sobem, respondem `/healthz` e `/readyz`, rodam como
  usuário sem privilégio e **emitem log em JSON**.

### Quatro bugs que a execução revelou

Ficam registrados porque nenhum deles apareceria em revisão de código:

1. **`email-validator` rejeita o TLD `.local`** como domínio de uso especial —
   o próprio usuário do seed (`admin@ai-hub.local`) não conseguia entrar.
   Identidade agora usa um tipo próprio (`EmailAddress`, que normaliza e exige
   formato plausível); `EmailStr` continua onde o endereço precisa ser
   entregável de fato (contato de time).
2. **`token_urlsafe` gera `_`**, e o `split("_")` sem limite partia o segredo da
   chave de API — invalidando chaves legítimas de forma **intermitente**, só
   quando o sorteio incluía um underscore. Corrigido com `maxsplit=3` e coberto
   por um teste que gera 200 chaves.
3. **`structlog.stdlib.add_logger_name` exige `logger.name`**, atributo que o
   `PrintLogger` não tem: worker e scheduler entravam em loop de restart.
4. **Log de produção saía legível em vez de JSON.** Módulos criam o logger no
   topo, antes de `configure_logging()` rodar; um `.bind()` ali materializa a
   configuração e congela o renderizador padrão. Falha silenciosa — dev parece
   correto, e o problema só aparece quando alguém tenta consultar o log em
   produção. Hoje há teste de regressão para os dois modos.

## Derrubar

```bash
make down     # mantém os dados
make reset    # APAGA os volumes
```

`make reset` depois de F2 significa perder as bases indexadas — reindexáveis a
partir do Postgres, mas só se o Postgres não foi apagado junto.
