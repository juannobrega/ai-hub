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
| `web` | Vite + React | Hot reload por volume. O navegador chama sempre `/api/...` e o **proxy do Vite** encaminha para a API — sem CORS e sem cookie entre portas ([ADR-0027](../planning/05-decisoes/adr.md#adr-0027)) |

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

> **Não há variável de URL da API.** O frontend usa caminho relativo e o proxy
> resolve o destino: o Vite em desenvolvimento (`API_PROXY_TARGET`), o nginx em
> produção. Isso mantém o código do navegador idêntico nos dois ambientes e
> elimina CORS.

## Qualidade

```bash
make test      # pytest (backend) e vitest (frontend)
make lint      # ruff + mypy (backend) e tsc (frontend)
make fmt       # formata o backend
make verify    # tudo acima + conectividade com as dependências
```

O frontend tem testes **co-localizados**: `chain.test.ts` ao lado de
`chain.ts`. A lógica da cadeia de fallback mora fora do componente justamente
para poder ser testada.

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

Diferenças em relação a `dev`:

- **API:** pacote instalado (não editável), sem ferramentas de desenvolvimento,
  processo com usuário sem privilégio (`aihub`), `uvicorn --workers 2`, e
  **log em JSON por linha** em vez de legível.
- **Web:** estáticos construídos e servidos por **nginx**, que também encaminha
  `/api` para a API. Assets com hash recebem cache de um ano; o `index.html`,
  `no-store` — é ele que aponta para a versão nova dos assets.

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

### 2026-12-02 — camada de provedores (F1, parcial)

- **Suíte de contrato: 33 testes, 0,37 s, sem rede.** Os mesmos casos rodam
  contra Anthropic e OpenRouter: texto, chamada de ferramenta, streaming de
  ambos, concordância entre `chat()` e `stream()`, contagem de tokens e os sete
  códigos de erro com sua classificação de "retentável".
- **Catálogo do OpenRouter sincronizado de verdade:** 465 modelos de chat, com
  preço convertido de por-token para por-Mtok, detecção de ferramentas e visão.
  O endpoint é público, então isso funciona **antes** de existir qualquer chave.
- **28 verificações de API** no fluxo de provedores: credencial por referência,
  provedor global, sincronização idempotente, health check, habilitar modelo,
  dialog de impacto e as recusas (409 ao habilitar modelo de provedor
  desabilitado, 409 ao remover credencial em uso).
- Migração `0002` aplica, e `alembic check` não detecta divergência.
- Um teste verifica automaticamente o critério de aceite da ADR-0003: nenhum
  módulo fora dos adapters importa SDK de fornecedor.

### Descobertas da camada de provedores

1. **Os SDKs usam `httpx2`, não `httpx`.** respx e qualquer mock que
   monkeypatche o `httpx` não interceptam — e não falham: a chamada vai para a
   internet. Os adapters passaram a aceitar `http_client`, e os testes injetam
   `httpx2.MockTransport`.
2. **`GET /models` do OpenRouter responde 200 com chave inválida.** Usá-lo como
   health check daria falso positivo. A verificação usa `GET /key`, que
   responde 401 — confirmado por teste contra o serviço real.
3. **A Anthropic tem `models.list()`**, então o catálogo vem do provedor em vez
   de lista estática. A lista de bootstrap já estava desatualizada: o catálogo
   do OpenRouter lista famílias mais novas (`claude-opus-5.5`, `sonnet-5.5`,
   `haiku-5.5`, `fable-5.2`) do que a escrita à mão.
4. **`anthropic` 2.x e `openai` 3.x** — majors bem à frente dos pisos que eu
   havia posto no `pyproject`. Pisos ajustados para as majors verificadas.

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
5. **Leitura-após-escrita inconsistente.** O commit ficava no teardown da
   dependência de sessão, que o FastAPI executa **depois** de enviar a
   resposta. Quem recebia `201` e relia na hora podia não encontrar o que
   acabou de criar — exatamente o que a UI faz ao invalidar a query. Hoje todo
   endpoint de escrita commita explicitamente, e um teste cria e relê 12 vezes
   sem pausa.

## Derrubar

```bash
make down     # mantém os dados
make reset    # APAGA os volumes
```

`make reset` depois de F2 significa perder as bases indexadas — reindexáveis a
partir do Postgres, mas só se o Postgres não foi apagado junto.
