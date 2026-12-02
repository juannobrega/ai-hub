# 02 — Arquitetura

## 2.1 Princípios

1. **Configuração é dado, não código.** Agentes, workflows e rotinas são registros no
   Postgres — versionados, auditáveis, exportáveis como YAML.
2. **O runtime é agnóstico de provedor.** Nenhum módulo de domínio importa o SDK da
   Anthropic ou da OpenAI diretamente; tudo passa pela camada `providers`.
3. **Tudo que executa gera trace.** Cada chamada de LLM, ferramenta ou retrieval é um
   span persistido. Observabilidade não é opcional.
4. **Trabalho longo não vive no request.** Ingestão, rotinas e workflows rodam em
   workers; a API responde com um `run_id`.
5. **Segredos nunca no banco de aplicação.** O Postgres guarda apenas *referências*
   (`credential_ref`); o valor vive em cofre/env.
6. **Fronteira única.** UI e integrações consomem a mesma API pública versionada.

## 2.2 Visão de componentes

```mermaid
graph TB
    subgraph Clientes
        UI[Frontend — portal Backstage-like]
        SDK[SDK / CLI / integrações]
    end

    subgraph Plano de Controle
        API[API FastAPI<br/>REST + SSE + WebSocket]
        SCHED[Scheduler<br/>cron / next_run_at]
        BUS[Event Bus<br/>Redis Streams]
    end

    subgraph Plano de Execução
        ORCH[Orchestrator<br/>grafo de agentes]
        RT[Agent Runtime<br/>loop LLM + tools]
        WRK[Workers<br/>ingestão / rotinas / evals]
    end

    subgraph Camadas de Capacidade
        PROV[Providers<br/>Anthropic · OpenRouter · Embeddings]
        TOOLS[Tool Registry<br/>HTTP · OpenAPI · MCP · Python]
        RAG[Retrieval<br/>busca híbrida + rerank]
        GUARD[Guardrails]
    end

    subgraph Persistência
        PG[(PostgreSQL<br/>catálogo · runs · traces)]
        WV[(Weaviate<br/>vetores · BM25)]
        RDS[(Redis<br/>fila · cache · pubsub)]
        OBJ[(Object Store<br/>local em dev · S3 em prod)]
    end

    UI --> API
    SDK --> API
    API --> ORCH
    API --> PG
    API --> BUS
    SCHED --> BUS
    BUS --> WRK
    WRK --> ORCH
    WRK --> RAG
    ORCH --> RT
    RT --> PROV
    RT --> TOOLS
    RT --> RAG
    RT --> GUARD
    RAG --> WV
    RAG --> PROV
    RT --> PG
    WRK --> OBJ
    ORCH --> RDS
```

## 2.3 Stack

### Backend

| Camada | Escolha | Por quê |
|---|---|---|
| Linguagem | **Python 3.13+** | Ecossistema de IA maduro |
| API | **FastAPI** + Pydantic v2 | Async nativo, OpenAPI automático, validação forte |
| ORM / migrações | **SQLAlchemy 2.0** (async) + **Alembic** | Padrão de mercado, migrações versionadas |
| Banco | **PostgreSQL 17** | Catálogo, runs, traces, JSONB para configs |
| Vetores | **Weaviate** | Busca híbrida (vetor + BM25) nativa, multi-tenancy por KB |
| Fila / cache / pubsub | **Redis 7** + **Redis Streams** | Fila de jobs e barramento de eventos |
| Embeddings | **BGE-M3** local via `fastembed` (padrão) | Nenhum provedor disponível oferece embeddings ([ADR-0021](../05-decisoes/adr.md#adr-0021)) |
| Arquivos brutos | `ObjectStore` com adapters **local** (dev) e **S3** (prod) | [ADR-0023](../05-decisoes/adr.md#adr-0023) |
| Workers | **Arq** (async) | Async-native, integra direto com o stack asyncio da API |
| Agendamento | **Scheduler próprio** (polling transacional + `croniter` + `zoneinfo`) | `routines.next_run_at` é a única fonte de verdade da agenda ([ADR-0015](../05-decisoes/adr.md#adr-0015)) |
| Orquestração de grafos | **LangGraph** | Grafos com estado, checkpointing e human-in-the-loop |
| LLM | SDK `anthropic` + SDK `openai` (base_url OpenRouter) | Ver [provedores de LLM](provedores-llm.md) |
| Observabilidade | **OpenTelemetry** → spans próprios + exporter OTLP | Traces no Hub e, opcionalmente, fora |
| Pacotes | **uv** (`pyproject.toml` + `uv.lock`) | Resolução em segundos no CI; lockfile determinístico ([ADR-0016](../05-decisoes/adr.md#adr-0016)) |
| Qualidade | `ruff`, `mypy` estrito, `pytest`, `pytest-asyncio`, `testcontainers` | |

> **Nota sobre LangGraph:** usamos LangGraph apenas como *máquina de estados* da
> orquestração (nós são funções nossas). O acesso a modelos continua pela nossa camada
> `providers`, sem depender dos `chat models` do LangChain. Trade-off registrado em
> [ADR-0004](../05-decisoes/adr.md).

### Frontend

Decidido em [ADR-0013](../05-decisoes/adr.md#adr-0013) e [ADR-0019](../05-decisoes/adr.md#adr-0019).

| Camada | Escolha |
|---|---|
| Framework | **Next.js 15+** (App Router) + **TypeScript** estrito |
| Estilo | **Tailwind CSS** sobre camada de tokens ([design system](../01-produto/design-system.md)) |
| Componentes | **shadcn/ui** (Radix UI), copiados para o repo |
| Dados | **TanStack Query** + cliente gerado do OpenAPI (`openapi-typescript` + `openapi-fetch`) |
| Tabelas | **TanStack Table** + **TanStack Virtual** |
| Formulários | **React Hook Form** + **Zod** |
| Canvas de workflow / grafo | **React Flow** (+ `dagre` para layout) |
| Editores (prompt, JSON) | **CodeMirror 6** |
| Gráficos | **Recharts** |
| Pacotes | **pnpm** workspace |
| Testes | **Vitest** + Testing Library; **Playwright** nos fluxos críticos |

Especificação de telas e comportamento em
[Frontend e UX](../01-produto/frontend-ux.md); tokens, tipografia e cor em
[Design system](../01-produto/design-system.md).

**Regra que sobreviveu da decisão anterior:** a API pública é a única fronteira —
nenhuma regra de domínio vive no frontend.

## 2.4 Estrutura de pastas proposta

```
ai-hub/
├── docs/                        # esta documentação
├── docker-compose.yml           # postgres · weaviate · redis (ADR-0023)
├── apps/
│   ├── api/                     # FastAPI (plano de controle)
│   │   ├── src/ai_hub/
│   │   │   ├── main.py
│   │   │   ├── config.py            # Settings (pydantic-settings)
│   │   │   ├── api/v1/              # routers: agents, kbs, tools, workflows,
│   │   │   │                        #          routines, runs, providers, chat
│   │   │   ├── domain/              # modelos de domínio + regras (puro)
│   │   │   ├── db/                  # SQLAlchemy models, repos, Alembic
│   │   │   ├── providers/           # base.py, anthropic.py, openrouter.py,
│   │   │   │                        # embeddings/, registry.py, router.py
│   │   │   ├── runtime/             # loop do agente, tool-calling, streaming
│   │   │   ├── orchestration/       # grafos, padrões, barramento A2A
│   │   │   ├── knowledge/           # loaders, chunking, embedding, indexação
│   │   │   ├── retrieval/           # busca híbrida, rerank, citações
│   │   │   ├── tools/               # http, openapi, mcp, python, agent_as_tool
│   │   │   ├── guardrails/
│   │   │   ├── scheduling/          # scheduler, cron, triggers
│   │   │   ├── observability/       # spans, custo, métricas
│   │   │   └── security/            # auth, RBAC, secrets
│   │   └── tests/
│   ├── worker/                  # entrypoint Arq (compartilha ai_hub como lib)
│   └── scheduler/               # singleton: enfileira rotinas vencidas
├── web/                         # Next.js (App Router)
│   ├── app/                     # rotas: catálogo, entidades, playground, runs, admin
│   ├── components/              # design system + componentes de domínio
│   ├── lib/                     # cliente de API gerado, hooks de SSE, tokens
│   └── messages/                # strings pt-BR (ADR-0020)
└── packages/
    └── sdk-python/              # cliente oficial da API
```

## 2.5 Fluxos principais

### A) Execução de agente com RAG (síncrona, streaming)

```mermaid
sequenceDiagram
    participant U as UI
    participant A as API
    participant R as Runtime
    participant G as Guardrails
    participant RT as Retrieval
    participant P as Provider
    participant DB as Postgres

    U->>A: POST /v1/agents/{id}/invoke (stream=true)
    A->>DB: cria Run (status=running)
    A->>R: resolve AgentVersion (prompt, modelo, tools, KBs)
    R->>G: valida entrada (PII, tópicos)
    R->>RT: busca híbrida nas KBs vinculadas
    RT-->>R: top-k chunks + metadados de citação
    R->>P: messages.create(stream) com contexto + tool schemas
    loop enquanto houver tool_use
        P-->>R: tool_use
        R->>R: executa tool (span) / pede aprovação se exigido
        R->>P: tool_result
    end
    P-->>R: texto final (delta a delta)
    R-->>A: SSE: token · tool_call · citation · usage
    A-->>U: SSE
    R->>G: valida saída
    R->>DB: grava spans, tokens, custo; Run=succeeded
```

### B) Ingestão de conhecimento (assíncrona)

```mermaid
sequenceDiagram
    participant U as UI
    participant A as API
    participant OBJ as Object Storage
    participant Q as Redis (Arq)
    participant W as Worker
    participant P as Embeddings Provider
    participant WV as Weaviate
    participant DB as Postgres

    U->>A: POST /v1/knowledge-bases/{id}/sources
    A->>OBJ: guarda arquivo bruto (se upload)
    A->>DB: cria Source + Run(kind=ingestion)
    A->>Q: enfileira ingest_source
    W->>OBJ: baixa / W->>Fonte: crawl / clone
    W->>W: extrai texto (pdf, docx, html, md, código)
    W->>W: normaliza + chunk (ver §3.6)
    W->>P: embed(batch)
    W->>WV: upsert objetos (tenant = kb_id)
    W->>DB: Documents, Chunks, contadores, Run=succeeded
    W->>A: evento kb.indexed
```

### C) Rotina agendada com workflow multiagente

```mermaid
sequenceDiagram
    participant S as Scheduler
    participant Q as Redis
    participant W as Worker
    participant O as Orchestrator
    participant A1 as Agente Pesquisador
    participant A2 as Agente Redator
    participant DB as Postgres

    S->>Q: next_run_at vencido → enfileira routine_run
    Q->>W: consome
    W->>DB: cria Run(kind=routine) + checkpoint
    W->>O: executa Workflow (pipeline)
    O->>A1: step 1 (input do template da rotina)
    A1-->>O: saída + spans
    O->>A2: step 2 (recebe saída do step 1)
    A2-->>O: saída final
    O->>DB: Run=succeeded, custo agregado
    O->>Q: publica evento routine.succeeded (dispara webhooks)
```

## 2.6 Modos de deployment

| Ambiente | Forma |
|---|---|
| **Dev local** | `docker compose up` (Postgres, Weaviate, Redis) + API, worker e scheduler em hot-reload. Arquivos brutos no filesystem ([ADR-0023](../05-decisoes/adr.md#adr-0023)) |
| **Staging / Prod** | Servidor próprio gerenciado por **Coolify**, implantando o mesmo `docker-compose.yml` ([ADR-0022](../05-decisoes/adr.md#adr-0022)): `api` (N réplicas), `worker` (M réplicas), `scheduler` (**1 réplica — singleton**), Postgres, Weaviate, Redis e um endpoint S3-compatível |

Pontos de atenção operacional:

- O **scheduler é singleton**; usar *leader election* via lock no Postgres
  (`pg_advisory_lock`) para evitar disparo duplicado em caso de duas réplicas.
- **Idempotência** de runs por `idempotency_key` (webhooks podem reentregar).
- **Backpressure**: filas separadas por classe de trabalho (`ingestion`, `routines`,
  `evals`) para que uma reindexação grande não atrase rotinas críticas.
- Weaviate com **replicação** e backup agendado; o Postgres é a fonte de verdade do
  texto dos chunks, permitindo **reindexação completa** em caso de perda do índice.
