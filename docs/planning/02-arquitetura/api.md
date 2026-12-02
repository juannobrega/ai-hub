# API

## 1. Princípios

- Base: `/v1`. Versão na URL; mudança incompatível só em `/v2`.
- OpenAPI gerado automaticamente pelo FastAPI (`/v1/openapi.json`, docs em `/v1/docs`).
- Autenticação: `Authorization: Bearer <api_key>` (serviços) ou cookie de sessão
  OIDC (UI).
- Escopo por workspace: header `X-Workspace: <slug>` ou embutido na API key.
- Toda escrita aceita `Idempotency-Key`.
- Erros no formato **RFC 9457 (Problem Details)**.
- Paginação por cursor: `?limit=50&cursor=…` → `{ "data": [...], "next_cursor": "…" }`.
- Filtros padronizados: `?q=`, `?owner=`, `?tag=`, `?lifecycle=`, `?status=`,
  `?created_after=`.

## 2. Mapa de endpoints

### Catálogo

```
GET    /v1/catalog                      # busca unificada entre tipos
GET    /v1/catalog/graph?root=agent:slug # grafo de dependências
```

### Agentes

```
GET    /v1/agents
POST   /v1/agents
GET    /v1/agents/{id_or_slug}
PATCH  /v1/agents/{id}                        # metadados (nome, tags, owner)
DELETE /v1/agents/{id}                        # arquiva
GET    /v1/agents/{id}/versions
POST   /v1/agents/{id}/versions               # cria nova versão (imutável)
GET    /v1/agents/{id}/versions/{n}
GET    /v1/agents/{id}/versions/diff?from=3&to=4
POST   /v1/agents/{id}/publish                # {version: 4}
POST   /v1/agents/{id}/invoke                 # execução (ver §3)
POST   /v1/agents/{id}/fork
GET    /v1/agents/{id}/runs
```

### Bases de conhecimento

```
GET    /v1/knowledge-bases
POST   /v1/knowledge-bases
GET    /v1/knowledge-bases/{id}
PATCH  /v1/knowledge-bases/{id}
DELETE /v1/knowledge-bases/{id}
POST   /v1/knowledge-bases/{id}/reindex       # {embedding_model_id?}

GET    /v1/knowledge-bases/{id}/sources
POST   /v1/knowledge-bases/{id}/sources       # url|git|s3|sql...
POST   /v1/knowledge-bases/{id}/sources/upload  # multipart
POST   /v1/knowledge-bases/{id}/sources/{sid}/sync
DELETE /v1/knowledge-bases/{id}/sources/{sid}

GET    /v1/knowledge-bases/{id}/documents?q=&status=
GET    /v1/knowledge-bases/{id}/documents/{did}/chunks
POST   /v1/knowledge-bases/{id}/search        # teste de retrieval (ver §4)
```

### Ferramentas

```
GET    /v1/tools
POST   /v1/tools
GET    /v1/tools/{id}
PATCH  /v1/tools/{id}
POST   /v1/tools/{id}/test                    # {input: {...}} → resultado cru
POST   /v1/tools/import/openapi               # {spec_url|spec, operations[]}
GET    /v1/mcp-servers
POST   /v1/mcp-servers
POST   /v1/mcp-servers/{id}/discover          # lista tools do servidor
POST   /v1/mcp-servers/{id}/import            # {tool_names: [...]}
```

### Workflows

```
GET    /v1/workflows
POST   /v1/workflows
GET    /v1/workflows/{id}
PATCH  /v1/workflows/{id}
POST   /v1/workflows/{id}/validate            # checa ciclos, schemas, refs
POST   /v1/workflows/{id}/invoke
GET    /v1/workflows/{id}/runs
```

### Rotinas

```
GET    /v1/routines
POST   /v1/routines
GET    /v1/routines/{id}
PATCH  /v1/routines/{id}                      # inclui enabled: true|false
DELETE /v1/routines/{id}
POST   /v1/routines/{id}/run                  # {input?, dry_run?}
GET    /v1/routines/{id}/runs
GET    /v1/routines/{id}/schedule-preview?count=5
POST   /v1/hooks/{routine_slug}/{token}       # trigger webhook (público, HMAC)
```

### Execuções e traces

```
GET    /v1/runs?kind=&status=&subject_id=&from=&to=
GET    /v1/runs/{id}
GET    /v1/runs/{id}/spans                    # árvore completa
GET    /v1/runs/{id}/events                   # SSE: acompanha run em andamento
POST   /v1/runs/{id}/cancel
POST   /v1/runs/{id}/replay
GET    /v1/approvals?status=pending
POST   /v1/approvals/{id}/decide              # {decision, reason}
```

### Conversas

```
GET    /v1/conversations?subject_id=
POST   /v1/conversations
GET    /v1/conversations/{id}/messages
POST   /v1/conversations/{id}/messages        # continua a conversa (streaming)
GET    /v1/conversations/{id}/bus-messages    # log A2A
```

### Provedores, modelos, governança

```
GET    /v1/providers · POST · PATCH /{id} · POST /{id}/health-check
GET    /v1/providers/{id}/models/sync         # sincroniza catálogo (OpenRouter)
GET    /v1/models?modality=chat&enabled=true
GET    /v1/credentials · POST · DELETE        # nunca retorna valor, só metadados
GET    /v1/teams · /v1/users · /v1/api-keys
GET    /v1/budgets · POST · PATCH
GET    /v1/audit-log?resource_kind=&resource_id=
GET    /v1/metrics/cost?group_by=agent|team|model|day
GET    /v1/metrics/runs?group_by=status|day
```

### Avaliação

```
GET    /v1/eval-datasets · POST
POST   /v1/eval-datasets/{id}/cases
POST   /v1/eval-datasets/{id}/cases/from-run  # {run_id}
POST   /v1/evals/run                          # {dataset_id, subject_kind, subject_id, version?}
GET    /v1/evals/{id} · GET /v1/evals/{id}/results
```

### Compatibilidade

```
POST   /v1/compat/openai/chat/completions     # ?agent=slug — drop-in OpenAI
```

## 3. Invocação de agente

**Request**

```http
POST /v1/agents/suporte-n1/invoke
Content-Type: application/json
X-Workspace: default
Idempotency-Key: 018f3c...

{
  "input": { "message": "Como solicito reembolso de viagem?" },
  "conversation_id": null,
  "version": null,
  "stream": true,
  "overrides": { "temperature": 0.2, "top_k": 8 },
  "metadata": { "channel": "portal", "user_ref": "u-1234" }
}
```

`overrides` só é aceito para quem tem papel `builder`+ e é registrado no run
(`runs.input.overrides`) — ninguém altera o comportamento de um agente publicado
silenciosamente.

**Resposta síncrona** (`stream: false`)

```json
{
  "run_id": "018f…",
  "conversation_id": "018f…",
  "status": "succeeded",
  "output": {
    "text": "Para solicitar reembolso…",
    "structured": null
  },
  "citations": [
    { "chunk_id": "…", "document_id": "…", "title": "Política de Viagens v4",
      "uri": "https://intranet/…#sec-3", "score": 0.83, "heading_path": "Reembolso > Prazos" }
  ],
  "usage": { "tokens_in": 4210, "tokens_out": 318, "cache_read": 3800, "cost_usd": 0.0121 },
  "duration_ms": 3870,
  "trace_url": "/runs/018f…"
}
```

**Resposta em streaming** (`stream: true`) — `text/event-stream`, mesmo vocabulário
normalizado dos provedores (ver [provedores](provedores-llm.md)) mais eventos do Hub:

```
event: run_started
data: {"run_id":"018f…","agent":"suporte-n1","version":7}

event: retrieval
data: {"kb":"politicas-rh","k":8,"took_ms":120,"chunks":[{"id":"…","score":0.83}]}

event: text_delta
data: {"text":"Para solicitar "}

event: tool_call_start
data: {"id":"tu_1","name":"abrir_ticket"}

event: approval_required
data: {"approval_id":"018f…","tool":"abrir_ticket","input":{...}}

event: tool_result
data: {"id":"tu_1","status":"ok","took_ms":430}

event: citations
data: {"citations":[…]}

event: usage
data: {"tokens_in":4210,"tokens_out":318,"cost_usd":0.0121}

event: run_finished
data: {"status":"succeeded","duration_ms":3870}
```

Regras de streaming: heartbeat `: ping` a cada 15 s; `Last-Event-ID` permite retomar;
cancelar a conexão marca o run como `cancelled` e aborta a chamada ao provedor.

## 4. Teste de retrieval

```http
POST /v1/knowledge-bases/politicas-rh/search
{ "query": "prazo de reembolso", "top_k": 5, "alpha": 0.5,
  "rerank": true, "filters": { "tags": ["vigente"] } }
```

```json
{
  "took_ms": 143,
  "strategy": { "mode": "hybrid", "alpha": 0.5, "reranked": true },
  "results": [
    { "chunk_id": "…", "score": 0.91, "vector_score": 0.88, "bm25_score": 6.2,
      "rerank_score": 0.95, "text": "O reembolso deve ser solicitado em até 30 dias…",
      "document": { "title": "Política de Viagens v4", "uri": "https://…" },
      "heading_path": "Reembolso > Prazos" }
  ]
}
```

Expor `vector_score`, `bm25_score` e `rerank_score` separadamente é o que permite
ajustar `alpha` com base em evidência em vez de intuição.

## 5. Erros

```json
{
  "type": "https://ai-hub/errors/budget-exceeded",
  "title": "Orçamento excedido",
  "status": 402,
  "detail": "O time 'financeiro' atingiu o limite mensal de US$ 200.00.",
  "instance": "/v1/agents/analista-fiscal/invoke",
  "run_id": "018f…",
  "errors": []
}
```

| Status | Quando |
|---|---|
| 400 / 422 | Payload inválido (422 traz erros de campo do Pydantic) |
| 401 / 403 | Sem credencial / sem permissão (RBAC) |
| 404 | Entidade inexistente ou fora do workspace |
| 409 | Conflito (slug duplicado, publicar versão já publicada, overlap de rotina) |
| 402 | Orçamento excedido |
| 423 | Run aguardando aprovação |
| 429 | Rate limit do Hub (não do provedor) |
| 499 | Cliente cancelou o streaming |
| 502 / 504 | Falha ou timeout de provedor/ferramenta após retries |

## 6. Webhooks de saída

O Hub entrega eventos a URLs registradas:

```http
POST https://cliente/webhook
X-AIHub-Event: run.failed
X-AIHub-Delivery: 018f…
X-AIHub-Signature: sha256=…

{ "event": "run.failed", "at": "2026-12-01T18:02:11Z",
  "data": { "run_id": "…", "routine": "resumo-diario", "error": {...} } }
```

Assinatura HMAC-SHA256 do corpo; retry com backoff por até 24 h; *dead letter* visível
na UI.

## 7. Limites

| Limite | Valor padrão |
|---|---|
| Rate limit por API key | 60 req/min, 10 invokes concorrentes |
| Tamanho de upload | 100 MB por arquivo, 2 GB por fonte |
| `max_tokens` por invoke | limitado pelo `models.max_output_tokens` |
| Duração de streaming | 10 min (depois, consultar via `/runs/{id}`) |
| Payload de request | 10 MB |
