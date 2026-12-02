# Orquestração multiagente

## 1. Duas formas de um agente falar com outro

| Forma | Mecânica | Quando usar |
|---|---|---|
| **Agent-as-tool** (delegação) | O agente A tem o agente B registrado como ferramenta. A chama, B responde, A continua no controle. | Especialista consultado pontualmente. Simples, sem estado novo. |
| **Workflow** (orquestração) | Um orquestrador externo move o estado entre nós segundo uma topologia declarada. | Processos com várias etapas, paralelismo, condições, aprovação humana. |

A primeira é suficiente para a maioria dos casos e chega antes (Fase 4, item inicial).
A segunda é o que dá nome a "comunicação entre agentes" com histórico, paralelismo e
retomada.

## 2. Padrões de workflow

### 2.1 Pipeline (sequencial)

```
entrada → [Pesquisador] → [Analista] → [Redator] → saída
```

Cada nó recebe a saída do anterior (opcionalmente mapeada por template). Determinístico,
fácil de depurar — é o padrão padrão.

### 2.2 Supervisor (roteador + especialistas)

```mermaid
flowchart TD
    I[Entrada] --> S[Supervisor]
    S -->|classifica| A[Agente Fiscal]
    S -->|classifica| B[Agente Jurídico]
    S -->|classifica| C[Agente Suporte]
    A --> S
    B --> S
    C --> S
    S --> O[Resposta consolidada]
```

O supervisor decide a quem delegar (por classificação ou por tool call), recebe o
resultado e decide se encerra ou redireciona. Limite obrigatório de `max_hops`.

### 2.3 Grupo (discussão)

N agentes em rodadas, com um critério de parada: consenso declarado, número máximo de
rodadas ou um agente juiz. Caro e difícil de avaliar — **P2**, usado só quando o
problema é genuinamente deliberativo (revisão crítica, *red teaming*).

### 2.4 Grafo (geral)

Nós (agente, ferramenta, transformação, condição, aprovação humana, join) e arestas com
condição. Suporta paralelismo e loop com teto. É o superconjunto dos outros três — os
padrões acima são apenas *templates* que compilam para um grafo.

## 3. Definição declarativa

`workflows.definition` (JSONB, com schema Pydantic):

```json
{
  "kind": "graph",
  "entry": "triagem",
  "state_schema": {
    "type": "object",
    "properties": {
      "pergunta":  { "type": "string" },
      "categoria": { "type": "string" },
      "achados":   { "type": "array", "items": { "type": "object" } },
      "resposta":  { "type": "string" }
    },
    "required": ["pergunta"]
  },
  "nodes": [
    {
      "id": "triagem",
      "type": "agent",
      "agent": "classificador-de-demanda",
      "input":  { "texto": "{{state.pergunta}}" },
      "output": { "categoria": "$.categoria" }
    },
    {
      "id": "pesquisa_fiscal",
      "type": "agent",
      "agent": "especialista-fiscal",
      "input":  { "pergunta": "{{state.pergunta}}" },
      "output": { "achados": "$.achados" }
    },
    {
      "id": "pesquisa_juridica",
      "type": "agent",
      "agent": "especialista-juridico",
      "input":  { "pergunta": "{{state.pergunta}}" },
      "output": { "achados": "$.achados" }
    },
    { "id": "juntar", "type": "join", "strategy": "merge_arrays", "field": "achados" },
    {
      "id": "revisao_humana",
      "type": "human_approval",
      "when": "{{state.categoria == 'juridico'}}",
      "prompt": "Aprovar envio da resposta jurídica?",
      "timeout_s": 86400,
      "on_timeout": "fail"
    },
    {
      "id": "redacao",
      "type": "agent",
      "agent": "redator-final",
      "input":  { "achados": "{{state.achados}}", "pergunta": "{{state.pergunta}}" },
      "output": { "resposta": "$.texto" }
    }
  ],
  "edges": [
    { "from": "triagem", "to": "pesquisa_fiscal",   "when": "{{state.categoria == 'fiscal'}}" },
    { "from": "triagem", "to": "pesquisa_juridica", "when": "{{state.categoria == 'juridico'}}" },
    { "from": "triagem", "to": ["pesquisa_fiscal","pesquisa_juridica"],
      "when": "{{state.categoria == 'ambos'}}", "mode": "parallel" },
    { "from": ["pesquisa_fiscal","pesquisa_juridica"], "to": "juntar" },
    { "from": "juntar",         "to": "revisao_humana" },
    { "from": "revisao_humana", "to": "redacao" },
    { "from": "redacao",        "to": "__end__" }
  ],
  "limits": { "max_steps": 25, "timeout_s": 900, "max_cost_usd": 2.00 }
}
```

### Tipos de nó

| `type` | Função |
|---|---|
| `agent` | Invoca uma versão de agente |
| `tool` | Chama uma ferramenta diretamente (sem LLM) |
| `transform` | Expressão pura sobre o estado (template/JSONPath) |
| `condition` | Ramificação explícita |
| `join` | Espera N ramos e agrega (`merge_arrays`, `concat_text`, `first`, `vote`) |
| `human_approval` | Pausa e cria registro em `approvals` |
| `loop` | Repete um sub-grafo enquanto a condição valer, com `max_iterations` |
| `subworkflow` | Chama outro workflow (composição) |

## 4. Motor de execução

LangGraph como máquina de estados: a `definition` é **compilada** para um grafo
LangGraph, cujos nós são funções nossas (runtime de agente, executor de ferramenta,
avaliador de template). Ganhos diretos:

- **Checkpointing** do estado (checkpointer sobre Postgres) → pausa em
  `human_approval` e retomada horas depois, em outro processo;
- **interrupt/resume** nativo para human-in-the-loop;
- paralelismo de ramos e *fan-in* resolvidos pela biblioteca.

```mermaid
sequenceDiagram
    participant W as Worker
    participant C as Compilador
    participant G as Grafo (LangGraph)
    participant RT as Agent Runtime
    participant DB as Postgres

    W->>DB: Run(kind=workflow, status=running)
    W->>C: definition (JSONB) → grafo
    C->>G: compile(checkpointer=Postgres)
    loop por nó
        G->>RT: executa nó (agente/tool/transform)
        RT->>DB: span(kind=workflow_step) + spans filhos
        RT-->>G: patch do estado
        G->>DB: checkpoint
    end
    alt nó human_approval
        G->>DB: approvals(pending); Run=awaiting_approval
        Note over W,G: processo encerra; retoma via POST /approvals/{id}/decide
    end
    G-->>W: estado final
    W->>DB: Run=succeeded + custo agregado
```

### Garantias e limites

- **Teto triplo** obrigatório por execução: `max_steps`, `timeout_s`, `max_cost_usd`.
  Estourar qualquer um encerra o run como `failed` com motivo explícito.
- **Detecção de ciclo** na validação da definição (exceto nós `loop`, que exigem
  `max_iterations`).
- Toda transição de estado é um checkpoint → run retomável e auditável.
- Erro em nó: política por nó (`fail_fast` padrão, `continue`, `retry`,
  `fallback_node`).

## 5. Barramento A2A

Mesmo quando a topologia é explícita, cada interação agente↔agente é registrada em
`bus_messages` — é isso que torna a comunicação **auditável** em vez de implícita no
prompt.

```json
{
  "correlation_id": "018f…",
  "from_agent_id": "supervisor",
  "to_agent_id":   "especialista-fiscal",
  "intent": "request",
  "payload": {
    "task": "Qual o tratamento de ICMS-ST nesta nota?",
    "context_refs": [
      { "kind": "chunk", "id": "…" },
      { "kind": "run",   "id": "…" }
    ],
    "expected_schema": { "type": "object", "properties": { "achados": {"type":"array"} } },
    "budget": { "max_cost_usd": 0.25, "deadline_s": 60 }
  },
  "deadline_at": "2026-12-01T18:04:00Z"
}
```

Princípios:

1. **Contexto por referência, não por cópia.** Passa-se `chunk_id` / `run_id`, e o
   destinatário rehidrata. Evita prompts inflados e vazamento acidental de contexto.
2. **Intenção explícita** (`request`, `response`, `handoff`, `event`, `broadcast`) —
   nada de "o agente entendeu pelo texto".
3. **Deadline e budget viajam com a mensagem**; o destinatário herda o orçamento
   restante do run pai.
4. **Correlação** por `correlation_id` → é possível reconstruir a árvore da conversa
   entre agentes mesmo com paralelismo.
5. `broadcast` publica no Redis Stream e pode acordar rotinas inscritas no evento.

## 6. Handoff

Transferência de controle (não de resposta): o agente A declara `handoff(B)`, e o
orquestrador move o turno para B **com um pacote de contexto declarado**:

```json
{ "intent": "handoff", "payload": {
    "reason": "fora do meu domínio",
    "summary": "Cliente quer cancelar contrato com multa; já confirmei dados cadastrais.",
    "carry": { "messages": "last_6", "state_keys": ["cliente_id","contrato_id"] }
}}
```

O que **não** está em `carry` não atravessa. Isso evita o padrão comum de "despejar
todo o histórico no próximo agente", que estoura contexto e dilui a instrução.

## 7. Observabilidade da orquestração

- Span `workflow_step` por nó, com `attributes.node_id`, `node_type`, `branch`.
- Runs filhos (`runs.parent_run_id`) para cada agente invocado → custo agregado sobe
  pela árvore.
- UI: grafo com o caminho percorrido destacado, nós coloridos por status, clique no nó
  abre o trace daquele passo (ver [Frontend e UX](../01-produto/frontend-ux.md)).

## 8. Antipadrões a evitar explicitamente

| Antipadrão | Problema | Mitigação no design |
|---|---|---|
| "Todos falam com todos" | custo explode, não converge | topologia declarada + `max_steps` |
| Contexto copiado em cascata | prompt cresce a cada hop | contexto por referência + `carry` |
| Supervisor sem critério de parada | loop infinito | `max_hops` obrigatório |
| Agente genérico com 30 ferramentas | escolhe mal a ferramenta | especialistas pequenos + roteador |
| Multiagente para problema sequencial | complexidade sem ganho | pipeline simples resolve; grupo só quando deliberativo |
