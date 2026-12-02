# 03 — Modelo de dados

Fonte de verdade: **PostgreSQL**. O **Weaviate** é um índice derivado e sempre
reconstruível a partir do Postgres + object storage.

## 3.1 Mapa de entidades

```mermaid
erDiagram
    TEAM ||--o{ AGENT : owns
    TEAM ||--o{ KNOWLEDGE_BASE : owns
    AGENT ||--o{ AGENT_VERSION : "has versions"
    AGENT_VERSION }o--|| MODEL : uses
    AGENT_VERSION }o--o{ TOOL : binds
    AGENT_VERSION }o--o{ KNOWLEDGE_BASE : binds
    PROVIDER ||--o{ MODEL : offers
    KNOWLEDGE_BASE ||--o{ KB_SOURCE : has
    KB_SOURCE ||--o{ DOCUMENT : yields
    DOCUMENT ||--o{ CHUNK : "split into"
    WORKFLOW ||--o{ WORKFLOW_NODE : contains
    WORKFLOW_NODE }o--|| AGENT : references
    ROUTINE }o--|| WORKFLOW : targets
    ROUTINE ||--o{ RUN : produces
    RUN ||--o{ SPAN : contains
    RUN ||--o{ APPROVAL : "may require"
    CONVERSATION ||--o{ MESSAGE : contains
    CONVERSATION ||--o{ BUS_MESSAGE : "a2a log"
```

## 3.2 Convenções

- PK `uuid` (v7, ordenável por tempo) em todas as tabelas.
- `slug` único e legível por entidade de catálogo (usado em URLs e na API).
- `created_at` / `updated_at` `timestamptz`, default `now()`.
- Soft delete via `archived_at` nas entidades de catálogo; hard delete só em
  `documents`/`chunks`.
- Configurações flexíveis em `jsonb`, **sempre** com schema Pydantic correspondente no
  código (o JSONB não é desculpa para dado sem contrato).
- Coluna `workspace_id` em toda entidade de catálogo (multi-tenancy interno), com RLS
  opcional na Fase 7.

## 3.3 Catálogo e identidade

```sql
CREATE TABLE workspaces (
  id          uuid PRIMARY KEY,
  slug        text UNIQUE NOT NULL,
  name        text NOT NULL,
  created_at  timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE teams (
  id            uuid PRIMARY KEY,
  workspace_id  uuid NOT NULL REFERENCES workspaces(id),
  slug          text NOT NULL,
  name          text NOT NULL,
  contact_email text,
  UNIQUE (workspace_id, slug)
);

CREATE TABLE users (
  id            uuid PRIMARY KEY,
  email         text UNIQUE NOT NULL,
  display_name  text NOT NULL,
  avatar_url    text,
  is_active     boolean NOT NULL DEFAULT true,
  created_at    timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE memberships (
  user_id  uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  team_id  uuid NOT NULL REFERENCES teams(id) ON DELETE CASCADE,
  role     text NOT NULL,          -- owner | maintainer | member
  PRIMARY KEY (user_id, team_id)
);

-- Credenciais nunca em texto claro: apenas a referência ao cofre.
CREATE TABLE credentials (
  id            uuid PRIMARY KEY,
  workspace_id  uuid NOT NULL REFERENCES workspaces(id),
  slug          text NOT NULL,
  kind          text NOT NULL,     -- api_key | oauth2 | basic | bearer | header
  backend       text NOT NULL,     -- env | vault | aws_sm | gcp_sm
  ref           text NOT NULL,     -- ex.: "ANTHROPIC_API_KEY" ou "kv/ai-hub/openrouter"
  last_used_at  timestamptz,
  UNIQUE (workspace_id, slug)
);
```

## 3.4 Provedores e modelos

```sql
CREATE TABLE providers (
  id             uuid PRIMARY KEY,
  workspace_id   uuid NOT NULL REFERENCES workspaces(id),
  slug           text NOT NULL,               -- anthropic | openrouter | ...
  kind           text NOT NULL,               -- anthropic | openai_compatible | voyage | local
  display_name   text NOT NULL,
  base_url       text,                        -- null = default do SDK
  credential_id  uuid REFERENCES credentials(id),
  capabilities   jsonb NOT NULL DEFAULT '{}', -- {chat, embeddings, rerank, vision, tools}
  config         jsonb NOT NULL DEFAULT '{}', -- headers extra, org, timeouts
  enabled        boolean NOT NULL DEFAULT true,
  health_status  text,                        -- ok | degraded | down
  health_checked_at timestamptz,
  UNIQUE (workspace_id, slug)
);

CREATE TABLE models (
  id                 uuid PRIMARY KEY,
  provider_id        uuid NOT NULL REFERENCES providers(id) ON DELETE CASCADE,
  model_ref          text NOT NULL,           -- "claude-opus-5", "anthropic/claude-opus-5"
  display_name       text NOT NULL,
  family             text,                    -- claude | gpt | llama | embedding
  modality           text NOT NULL,           -- chat | embedding | rerank
  context_window     integer,
  max_output_tokens  integer,
  supports_tools     boolean NOT NULL DEFAULT false,
  supports_vision    boolean NOT NULL DEFAULT false,
  supports_streaming boolean NOT NULL DEFAULT true,
  price_in_per_mtok  numeric(12,4),
  price_out_per_mtok numeric(12,4),
  embedding_dim      integer,                 -- só para modality=embedding
  enabled            boolean NOT NULL DEFAULT true,
  deprecated_at      timestamptz,
  UNIQUE (provider_id, model_ref)
);
```

## 3.5 Agentes

```sql
CREATE TABLE agents (
  id                  uuid PRIMARY KEY,
  workspace_id        uuid NOT NULL REFERENCES workspaces(id),
  slug                text NOT NULL,
  name                text NOT NULL,
  description         text,
  owner_team_id       uuid REFERENCES teams(id),
  lifecycle           text NOT NULL DEFAULT 'draft',  -- draft|published|deprecated
  current_version_id  uuid,                           -- FK adiada p/ agent_versions
  tags                text[] NOT NULL DEFAULT '{}',
  visibility          text NOT NULL DEFAULT 'workspace', -- private|team|workspace
  created_by          uuid REFERENCES users(id),
  created_at          timestamptz NOT NULL DEFAULT now(),
  updated_at          timestamptz NOT NULL DEFAULT now(),
  archived_at         timestamptz,
  UNIQUE (workspace_id, slug)
);

-- Imutável: toda alteração cria uma nova versão.
CREATE TABLE agent_versions (
  id             uuid PRIMARY KEY,
  agent_id       uuid NOT NULL REFERENCES agents(id) ON DELETE CASCADE,
  version        integer NOT NULL,
  system_prompt  text NOT NULL,
  model_id       uuid NOT NULL REFERENCES models(id),
  fallback_model_ids uuid[] NOT NULL DEFAULT '{}',
  params         jsonb NOT NULL DEFAULT '{}',  -- temperature, max_tokens, top_p, stop
  tool_bindings  jsonb NOT NULL DEFAULT '[]',  -- [{tool_id, alias, approval, config}]
  kb_bindings    jsonb NOT NULL DEFAULT '[]',  -- [{kb_id, top_k, filters, mode}]
  retrieval      jsonb NOT NULL DEFAULT '{}',  -- strategy, alpha, rerank, max_context_tokens
  guardrails     jsonb NOT NULL DEFAULT '{}',  -- input/output checks
  memory         jsonb NOT NULL DEFAULT '{}',  -- window, summarization, store
  output_schema  jsonb,                        -- JSON Schema p/ saída estruturada
  limits         jsonb NOT NULL DEFAULT '{}',  -- max_iterations, timeout_s, max_cost_usd
  changelog      text,
  created_by     uuid REFERENCES users(id),
  created_at     timestamptz NOT NULL DEFAULT now(),
  UNIQUE (agent_id, version)
);

ALTER TABLE agents
  ADD CONSTRAINT agents_current_version_fk
  FOREIGN KEY (current_version_id) REFERENCES agent_versions(id);
```

### Exemplo de `agent_versions.tool_bindings`

```json
[
  { "tool_id": "…", "alias": "buscar_cliente", "approval": "auto" },
  { "tool_id": "…", "alias": "abrir_ticket",  "approval": "human",
    "config": { "default_queue": "suporte-n2" } }
]
```

## 3.6 Conhecimento (RAG)

```sql
CREATE TABLE knowledge_bases (
  id                  uuid PRIMARY KEY,
  workspace_id        uuid NOT NULL REFERENCES workspaces(id),
  slug                text NOT NULL,
  name                text NOT NULL,
  description         text,
  owner_team_id       uuid REFERENCES teams(id),
  embedding_model_id  uuid NOT NULL REFERENCES models(id),
  chunking            jsonb NOT NULL DEFAULT '{}',  -- ver abaixo
  weaviate_tenant     text NOT NULL,                -- = id da KB
  status              text NOT NULL DEFAULT 'empty',-- empty|indexing|ready|error|stale
  doc_count           integer NOT NULL DEFAULT 0,
  chunk_count         integer NOT NULL DEFAULT 0,
  bytes_total         bigint  NOT NULL DEFAULT 0,
  last_indexed_at     timestamptz,
  tags                text[] NOT NULL DEFAULT '{}',
  archived_at         timestamptz,
  UNIQUE (workspace_id, slug)
);

CREATE TABLE kb_sources (
  id            uuid PRIMARY KEY,
  kb_id         uuid NOT NULL REFERENCES knowledge_bases(id) ON DELETE CASCADE,
  kind          text NOT NULL,   -- upload|url|sitemap|git|s3|gdrive|confluence|notion|sql|api
  name          text NOT NULL,
  config        jsonb NOT NULL,  -- url, repo+branch+globs, bucket+prefix, query...
  credential_id uuid REFERENCES credentials(id),
  schedule_cron text,            -- re-sync automático
  sync_mode     text NOT NULL DEFAULT 'full', -- full|incremental
  last_sync_at  timestamptz,
  last_run_id   uuid,
  status        text NOT NULL DEFAULT 'pending',
  error         text
);

CREATE TABLE documents (
  id            uuid PRIMARY KEY,
  kb_id         uuid NOT NULL REFERENCES knowledge_bases(id) ON DELETE CASCADE,
  source_id     uuid REFERENCES kb_sources(id) ON DELETE CASCADE,
  external_id   text,            -- id na origem (p/ sync incremental)
  uri           text,            -- link canônico p/ citação
  title         text,
  mime_type     text,
  content_hash  text NOT NULL,   -- sha256 → evita reprocessar inalterado
  bytes         bigint,
  storage_key   text,            -- chave no object storage
  metadata      jsonb NOT NULL DEFAULT '{}',
  status        text NOT NULL DEFAULT 'pending', -- pending|indexed|failed|skipped
  error         text,
  indexed_at    timestamptz,
  UNIQUE (kb_id, source_id, external_id)
);

-- Texto do chunk fica no Postgres (citação + reindexação); vetor fica no Weaviate.
CREATE TABLE chunks (
  id            uuid PRIMARY KEY,
  document_id   uuid NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
  kb_id         uuid NOT NULL REFERENCES knowledge_bases(id) ON DELETE CASCADE,
  ordinal       integer NOT NULL,
  text          text NOT NULL,
  token_count   integer,
  heading_path  text,            -- "Título > Seção > Subseção"
  page          integer,
  metadata      jsonb NOT NULL DEFAULT '{}',
  weaviate_uuid uuid,
  UNIQUE (document_id, ordinal)
);
CREATE INDEX chunks_kb_idx ON chunks (kb_id);
```

### `knowledge_bases.chunking` (contrato)

```json
{
  "strategy": "recursive",        // recursive | markdown | semantic | code | fixed
  "max_tokens": 800,
  "overlap_tokens": 120,
  "respect_headings": true,
  "include_heading_path": true,
  "min_chunk_tokens": 80
}
```

## 3.7 Ferramentas

```sql
CREATE TABLE tools (
  id              uuid PRIMARY KEY,
  workspace_id    uuid NOT NULL REFERENCES workspaces(id),
  slug            text NOT NULL,
  name            text NOT NULL,
  description     text NOT NULL,            -- vai para o prompt: precisa ser boa
  kind            text NOT NULL,            -- http|openapi|mcp|python|agent|retrieval
  input_schema    jsonb NOT NULL,           -- JSON Schema exposto ao modelo
  spec            jsonb NOT NULL,           -- endpoint/método/template, URL do MCP, etc.
  credential_id   uuid REFERENCES credentials(id),
  approval_policy text NOT NULL DEFAULT 'auto', -- auto | human
  side_effect     text NOT NULL DEFAULT 'read',  -- read | write | destructive
  timeout_ms      integer NOT NULL DEFAULT 30000,
  rate_limit      jsonb NOT NULL DEFAULT '{}',
  owner_team_id   uuid REFERENCES teams(id),
  enabled         boolean NOT NULL DEFAULT true,
  UNIQUE (workspace_id, slug)
);

CREATE TABLE mcp_servers (
  id            uuid PRIMARY KEY,
  workspace_id  uuid NOT NULL REFERENCES workspaces(id),
  slug          text NOT NULL,
  transport     text NOT NULL,   -- stdio | http | sse
  config        jsonb NOT NULL,  -- command+args ou url+headers
  credential_id uuid REFERENCES credentials(id),
  discovered_tools jsonb NOT NULL DEFAULT '[]',
  last_discovery_at timestamptz,
  enabled       boolean NOT NULL DEFAULT true,
  UNIQUE (workspace_id, slug)
);
```

## 3.8 Workflows e rotinas

```sql
CREATE TABLE workflows (
  id            uuid PRIMARY KEY,
  workspace_id  uuid NOT NULL REFERENCES workspaces(id),
  slug          text NOT NULL,
  name          text NOT NULL,
  description   text,
  kind          text NOT NULL,   -- pipeline | supervisor | group | graph
  definition    jsonb NOT NULL,  -- ver orquestracao-multiagente.md
  input_schema  jsonb,
  output_schema jsonb,
  owner_team_id uuid REFERENCES teams(id),
  lifecycle     text NOT NULL DEFAULT 'draft',
  version       integer NOT NULL DEFAULT 1,
  limits        jsonb NOT NULL DEFAULT '{}',  -- max_steps, timeout_s, max_cost_usd
  UNIQUE (workspace_id, slug)
);

CREATE TABLE routines (
  id              uuid PRIMARY KEY,
  workspace_id    uuid NOT NULL REFERENCES workspaces(id),
  slug            text NOT NULL,
  name            text NOT NULL,
  target_kind     text NOT NULL,   -- agent | workflow
  target_id       uuid NOT NULL,
  target_version  integer,         -- null = sempre a versão publicada
  trigger         jsonb NOT NULL,  -- ver rotinas-e-triggers.md
  input_template  jsonb NOT NULL DEFAULT '{}',
  retry_policy    jsonb NOT NULL DEFAULT '{"max_attempts":3,"backoff":"exponential"}',
  timeout_s       integer NOT NULL DEFAULT 900,
  concurrency     text NOT NULL DEFAULT 'skip', -- skip | queue | parallel
  on_success      jsonb NOT NULL DEFAULT '[]',  -- notificações / webhooks
  on_failure      jsonb NOT NULL DEFAULT '[]',
  enabled         boolean NOT NULL DEFAULT true,
  next_run_at     timestamptz,
  last_run_at     timestamptz,
  owner_team_id   uuid REFERENCES teams(id),
  UNIQUE (workspace_id, slug)
);
CREATE INDEX routines_due_idx ON routines (next_run_at) WHERE enabled;
```

## 3.9 Execução e observabilidade

```sql
CREATE TABLE runs (
  id               uuid PRIMARY KEY,
  workspace_id     uuid NOT NULL REFERENCES workspaces(id),
  kind             text NOT NULL,   -- agent|workflow|routine|ingestion|eval
  subject_kind     text NOT NULL,
  subject_id       uuid NOT NULL,
  subject_version  integer,
  parent_run_id    uuid REFERENCES runs(id),
  routine_id       uuid REFERENCES routines(id),
  conversation_id  uuid,
  trigger_source   text NOT NULL,   -- ui|api|cron|webhook|event|agent|manual
  idempotency_key  text,
  status           text NOT NULL,   -- queued|running|awaiting_approval|succeeded|failed|cancelled|timeout
  input            jsonb,
  output           jsonb,
  error            jsonb,           -- {type, message, provider_code, retryable}
  tokens_in        bigint NOT NULL DEFAULT 0,
  tokens_out       bigint NOT NULL DEFAULT 0,
  cost_usd         numeric(12,6) NOT NULL DEFAULT 0,
  attempt          integer NOT NULL DEFAULT 1,
  actor_user_id    uuid REFERENCES users(id),
  queued_at        timestamptz NOT NULL DEFAULT now(),
  started_at       timestamptz,
  finished_at      timestamptz,
  duration_ms      integer,
  UNIQUE (workspace_id, idempotency_key)
);
CREATE INDEX runs_subject_idx ON runs (subject_kind, subject_id, queued_at DESC);
CREATE INDEX runs_status_idx  ON runs (status) WHERE status IN ('queued','running','awaiting_approval');

CREATE TABLE spans (
  id             uuid PRIMARY KEY,
  run_id         uuid NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
  parent_span_id uuid REFERENCES spans(id) ON DELETE CASCADE,
  kind           text NOT NULL,   -- llm|tool|retrieval|guardrail|agent|workflow_step|embedding
  name           text NOT NULL,
  status         text NOT NULL,   -- ok|error|skipped
  input          jsonb,
  output         jsonb,
  attributes     jsonb NOT NULL DEFAULT '{}',
  -- llm: provider, model, tokens_in/out, cache_read, finish_reason, retries
  -- tool: tool_slug, http_status, approved_by
  -- retrieval: kb_ids, strategy, k, scores, chunk_ids
  tokens_in      integer,
  tokens_out     integer,
  cost_usd       numeric(12,6),
  started_at     timestamptz NOT NULL,
  ended_at       timestamptz,
  duration_ms    integer
);
CREATE INDEX spans_run_idx ON spans (run_id, started_at);
```

> **Retenção:** `runs`/`spans` crescem rápido. Particionar `spans` por mês
> (`PARTITION BY RANGE (started_at)`), reter payloads completos por 30 dias e
> manter agregados (`run_daily_metrics`) indefinidamente.

## 3.10 Conversas e barramento A2A

```sql
CREATE TABLE conversations (
  id            uuid PRIMARY KEY,
  workspace_id  uuid NOT NULL REFERENCES workspaces(id),
  title         text,
  channel       text NOT NULL,   -- playground|api|routine|a2a|slack|web
  subject_kind  text,            -- agent | workflow
  subject_id    uuid,
  created_by    uuid REFERENCES users(id),
  metadata      jsonb NOT NULL DEFAULT '{}',
  created_at    timestamptz NOT NULL DEFAULT now(),
  last_activity_at timestamptz
);

CREATE TABLE messages (
  id              uuid PRIMARY KEY,
  conversation_id uuid NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
  run_id          uuid REFERENCES runs(id),
  seq             bigint NOT NULL,
  role            text NOT NULL,   -- user|assistant|system|tool
  sender_kind     text NOT NULL,   -- user|agent|system|tool
  sender_id       uuid,
  content         jsonb NOT NULL,  -- blocos: text | image | tool_use | tool_result
  citations       jsonb NOT NULL DEFAULT '[]',
  tokens          integer,
  created_at      timestamptz NOT NULL DEFAULT now(),
  UNIQUE (conversation_id, seq)
);

-- Log auditável de comunicação agente↔agente (ver orquestracao-multiagente.md)
CREATE TABLE bus_messages (
  id              uuid PRIMARY KEY,
  conversation_id uuid REFERENCES conversations(id) ON DELETE CASCADE,
  run_id          uuid REFERENCES runs(id),
  from_agent_id   uuid REFERENCES agents(id),
  to_agent_id     uuid REFERENCES agents(id),
  intent          text NOT NULL,   -- request|response|handoff|event|broadcast
  correlation_id  uuid NOT NULL,
  payload         jsonb NOT NULL,
  status          text NOT NULL DEFAULT 'pending', -- pending|delivered|answered|failed|expired
  deadline_at     timestamptz,
  created_at      timestamptz NOT NULL DEFAULT now()
);
```

## 3.11 Governança

```sql
CREATE TABLE approvals (
  id          uuid PRIMARY KEY,
  run_id      uuid NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
  span_id     uuid REFERENCES spans(id),
  kind        text NOT NULL,   -- tool_call | publish | budget_override
  payload     jsonb NOT NULL,
  status      text NOT NULL DEFAULT 'pending', -- pending|approved|rejected|expired
  requested_at timestamptz NOT NULL DEFAULT now(),
  expires_at  timestamptz,
  decided_by  uuid REFERENCES users(id),
  decided_at  timestamptz,
  reason      text
);

CREATE TABLE budgets (
  id           uuid PRIMARY KEY,
  workspace_id uuid NOT NULL REFERENCES workspaces(id),
  scope_kind   text NOT NULL,   -- workspace|team|agent|routine
  scope_id     uuid,
  period       text NOT NULL,   -- day|month
  limit_usd    numeric(12,2) NOT NULL,
  on_exceed    text NOT NULL DEFAULT 'block', -- block|warn
  UNIQUE (workspace_id, scope_kind, scope_id, period)
);

CREATE TABLE audit_log (
  id            bigserial PRIMARY KEY,
  workspace_id  uuid NOT NULL,
  actor_kind    text NOT NULL,   -- user|api_key|system|agent
  actor_id      uuid,
  action        text NOT NULL,   -- agent.publish, kb.source.delete, ...
  resource_kind text NOT NULL,
  resource_id   uuid,
  before        jsonb,
  after         jsonb,
  ip            inet,
  user_agent    text,
  at            timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX audit_resource_idx ON audit_log (resource_kind, resource_id, at DESC);
```

## 3.12 Avaliação (evals)

```sql
CREATE TABLE eval_datasets (
  id uuid PRIMARY KEY, workspace_id uuid NOT NULL, slug text NOT NULL,
  name text NOT NULL, description text, UNIQUE (workspace_id, slug)
);
CREATE TABLE eval_cases (
  id uuid PRIMARY KEY,
  dataset_id uuid NOT NULL REFERENCES eval_datasets(id) ON DELETE CASCADE,
  input jsonb NOT NULL, expected jsonb, assertions jsonb NOT NULL DEFAULT '[]',
  tags text[] NOT NULL DEFAULT '{}'
);
CREATE TABLE eval_runs (
  id uuid PRIMARY KEY, run_id uuid REFERENCES runs(id),
  dataset_id uuid NOT NULL REFERENCES eval_datasets(id),
  subject_kind text NOT NULL, subject_id uuid NOT NULL, subject_version integer,
  metrics jsonb NOT NULL DEFAULT '{}',   -- pass_rate, faithfulness, cost, p95_latency
  status text NOT NULL, created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE eval_results (
  id uuid PRIMARY KEY,
  eval_run_id uuid NOT NULL REFERENCES eval_runs(id) ON DELETE CASCADE,
  case_id uuid NOT NULL REFERENCES eval_cases(id),
  output jsonb, passed boolean, scores jsonb, judge_rationale text,
  cost_usd numeric(12,6), duration_ms integer
);
```

## 3.13 Schema Weaviate

Uma única coleção com **multi-tenancy** (tenant = `kb_id`), vetores fornecidos pela
aplicação (`vectorizer: none`) para que a escolha do modelo de embedding seja
explícita e auditável.

```json
{
  "class": "Chunk",
  "vectorizer": "none",
  "multiTenancyConfig": { "enabled": true, "autoTenantCreation": true },
  "vectorIndexType": "hnsw",
  "vectorIndexConfig": { "distance": "cosine", "ef": 128, "maxConnections": 32 },
  "invertedIndexConfig": { "bm25": { "b": 0.75, "k1": 1.2 } },
  "properties": [
    { "name": "text",         "dataType": ["text"] },
    { "name": "chunkId",      "dataType": ["text"], "indexSearchable": false },
    { "name": "documentId",   "dataType": ["text"], "indexSearchable": false },
    { "name": "kbId",         "dataType": ["text"], "indexSearchable": false },
    { "name": "sourceId",     "dataType": ["text"], "indexSearchable": false },
    { "name": "title",        "dataType": ["text"] },
    { "name": "uri",          "dataType": ["text"], "indexSearchable": false },
    { "name": "headingPath",  "dataType": ["text"] },
    { "name": "ordinal",      "dataType": ["int"]  },
    { "name": "page",         "dataType": ["int"]  },
    { "name": "tags",         "dataType": ["text[]"] },
    { "name": "lang",         "dataType": ["text"], "indexSearchable": false },
    { "name": "updatedAt",    "dataType": ["date"] }
  ]
}
```

**Busca híbrida padrão:** `hybrid(query, alpha=0.5)` (0 = só BM25, 1 = só vetor),
`limit = top_k * 3`, seguida de rerank opcional e corte por orçamento de contexto.

**Regra de consistência:** o `chunks.weaviate_uuid` é determinístico
(`uuid5(namespace=kb_id, name=chunk_id)`), tornando o upsert idempotente e permitindo
detectar divergências entre Postgres e Weaviate por contagem por tenant.
