# Rotinas e triggers

Uma **rotina** é a união de três coisas: um *alvo* (agente ou workflow), um *trigger*
(quando disparar) e uma *política de execução* (entrada, retry, concorrência, ações
pós-execução).

## 1. Tipos de trigger

### 1.1 Cron

```json
{
  "type": "cron",
  "expression": "0 7 * * 1-5",
  "timezone": "America/Sao_Paulo",
  "jitter_s": 30,
  "start_at": "2026-12-01T00:00:00Z",
  "end_at": null
}
```

- Timezone obrigatório (horário de verão e fusos quebram cron ingênuo).
- `jitter_s` espalha disparos simultâneos de muitas rotinas.
- A UI mostra as **próximas 5 execuções** calculadas, para validar a expressão antes
  de salvar.

### 1.2 Webhook

```json
{
  "type": "webhook",
  "auth": "hmac_sha256",
  "secret_credential_id": "…",
  "idempotency_header": "X-Request-Id",
  "allowed_ips": ["203.0.113.0/24"],
  "payload_schema": { "type": "object", "required": ["cliente_id"] }
}
```

- URL gerada: `POST /v1/hooks/{routine_slug}/{token}`.
- Assinatura HMAC verificada antes de enfileirar; corpo validado contra
  `payload_schema` → rejeição com 422 em vez de run quebrado.
- Idempotência: `runs.idempotency_key = hash(routine_id, header)`; reentrega devolve o
  run existente (200) em vez de executar de novo.

### 1.3 Evento interno

```json
{ "type": "event", "event": "kb.indexed", "filter": { "kb_slug": "politicas-rh" } }
```

Eventos previstos: `kb.indexed`, `kb.source.failed`, `agent.published`,
`run.failed`, `run.succeeded`, `approval.pending`, `budget.exceeded`,
`routine.missed`. Publicados em Redis Streams; o consumidor de rotinas filtra e
enfileira. Isso permite encadear automações (ex.: *quando a KB reindexar, rodar o eval
de regressão do agente que a usa*).

### 1.4 Manual

Botão "Executar agora" com formulário derivado do `input_schema` do alvo. Suporta
**dry run** (`side_effect: read` apenas; ferramentas de escrita são bloqueadas).

## 2. Entrada da rotina

`routines.input_template` com substituição no momento do disparo:

```json
{
  "pergunta": "Resuma os incidentes de {{now | date('YYYY-MM-DD', tz='America/Sao_Paulo')}}",
  "cliente_id": "{{trigger.payload.cliente_id}}",
  "janela_dias": 1,
  "token_api": "{{secret('jira-api-token')}}"
}
```

Variáveis disponíveis: `now`, `trigger.payload`, `trigger.headers`, `routine`,
`last_run` (saída da execução anterior — permite rotinas incrementais), `secret(slug)`.

> `secret()` é resolvido no worker, **nunca** gravado no `runs.input` (o campo guarda o
> placeholder; o valor real não é persistido).

## 3. Ciclo de vida de uma execução

```mermaid
stateDiagram-v2
    [*] --> queued: trigger disparou
    queued --> running: worker pegou
    running --> awaiting_approval: nó human_approval
    awaiting_approval --> running: aprovado
    awaiting_approval --> cancelled: rejeitado / expirou
    running --> succeeded
    running --> failed: erro não retentável / retries esgotados
    running --> timeout: estourou timeout_s
    failed --> queued: retry (attempt+1)
    timeout --> queued: retry (se política permitir)
    succeeded --> [*]
    cancelled --> [*]
```

### Retry

```json
{ "max_attempts": 3, "backoff": "exponential", "base_delay_s": 30,
  "max_delay_s": 900, "retry_on": ["rate_limited","overloaded","timeout","tool_5xx"] }
```

Erros determinísticos (`invalid_request`, `content_filtered`, validação de schema)
**não** são retentados — repetir não muda o resultado e queima orçamento.

### Concorrência

| Modo | Comportamento quando a execução anterior ainda roda |
|---|---|
| `skip` (padrão) | Não dispara; registra run `cancelled` com motivo `overlap` |
| `queue` | Enfileira e executa em sequência (ordem preservada) |
| `parallel` | Dispara em paralelo, com limite `max_parallel` |

## 4. Scheduler

```mermaid
flowchart LR
    S[Scheduler<br/>singleton] -->|pg_advisory_lock| L{sou líder?}
    L -->|não| W[espera]
    L -->|sim| Q[SELECT rotinas<br/>WHERE enabled<br/>AND next_run_at <= now<br/>FOR UPDATE SKIP LOCKED]
    Q --> E[enfileira job em Redis]
    E --> U[UPDATE next_run_at = próximo cron]
    U --> Q
```

- Varredura a cada 10 s; `FOR UPDATE SKIP LOCKED` garante que duas réplicas nunca
  pegam a mesma rotina.
- `next_run_at` recalculado **antes** da execução → uma execução lenta não atrasa a
  cadência (respeitando a política de concorrência).
- **Rotina perdida** (downtime): se `next_run_at` ficou mais de `missed_threshold` no
  passado, não dispara retroativamente em rajada; registra run `cancelled` com
  `reason=missed` e emite evento `routine.missed`. Comportamento configurável por
  rotina (`catch_up: skip | run_once | run_all`).

## 5. Filas

Filas separadas no Redis para isolar classes de trabalho:

| Fila | Conteúdo | Concorrência típica |
|---|---|---|
| `routines` | execuções agendadas e webhooks | alta |
| `ingestion` | ingestão/reindexação de KB | média, intensiva em I/O |
| `evals` | execuções de avaliação | baixa (pode ser demorada) |
| `maintenance` | retenção, agregados, health checks | 1 |

Uma reindexação de 50 mil documentos não pode atrasar a rotina das 7h — essa é a razão
da separação.

## 6. Ações pós-execução

```json
{
  "on_success": [
    { "type": "webhook", "url": "https://…", "credential_id": "…" },
    { "type": "slack",   "channel": "#ia-ops", "template": "✅ {{routine.name}}: {{run.output.resumo}}" },
    { "type": "kb_write","kb_slug": "relatorios", "title": "{{now}}", "content": "{{run.output.texto}}" }
  ],
  "on_failure": [
    { "type": "slack", "channel": "#ia-alertas", "template": "❌ {{routine.name}} — {{run.error.message}}" },
    { "type": "event", "event": "routine.failed" }
  ]
}
```

`kb_write` fecha um ciclo útil: a saída de uma rotina alimenta uma base de conhecimento
consultada por outros agentes.

## 7. Exemplos de rotinas reais

| Rotina | Trigger | Alvo | Resultado |
|---|---|---|---|
| Resumo diário de incidentes | cron `0 7 * * 1-5` | workflow pipeline (coletor → analista → redator) | mensagem no Slack + documento na KB |
| Triagem de ticket novo | webhook do helpdesk | agente classificador | tag + fila no helpdesk |
| Revalidação de documentação | cron semanal | workflow (reindexar KB → eval de regressão) | alerta se `pass_rate` caiu |
| Monitor de preço de modelos | cron diário | agente + ferramenta HTTP (catálogo OpenRouter) | atualiza tabela `models` |
| Eval após publicação | evento `agent.published` | eval run | gate de qualidade |

## 8. Observabilidade

- Página da rotina: calendário/heatmap de execuções, duração p50/p95, taxa de sucesso,
  custo acumulado no período e próxima execução.
- Alertas: `routine.missed`, `N` falhas consecutivas, duração acima do baseline,
  custo acima do budget do escopo.
