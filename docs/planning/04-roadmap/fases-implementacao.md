# Fases de implementação

Nove fases. As estimativas supõem **1–2 pessoas** em dedicação razoável e servem para
ordenar, não como compromisso de data.

```
F0 Fundação ──► F1 Agentes ──► F2 Conhecimento ──► F3 Ferramentas ──┐
                   │                 │                              │
                   └── MVP utilizável ◄───────────────────────────── F4 Orquestração
                                                                      │
F5 Rotinas ──► F6 Observabilidade ──► F7 Governança/Evals ──► F8 Produção
```

**Marco MVP = F0 + F1 + F2.** Nesse ponto já é possível criar um agente com RAG,
testar no playground e consumir por API — valor real entregue antes de qualquer
funcionalidade multiagente.

---

## F0 — Fundação ✅ **concluída (2026-12-02)**

**Objetivo:** esqueleto rodando com `docker compose up` e um endpoint de verdade.
**Duração estimada:** ~1 semana.

Entregáveis:
- Monorepo com a estrutura de [arquitetura §2.4](../02-arquitetura/arquitetura.md).
- ✅ **`docker-compose.yml`: Postgres 17, Weaviate 1.40.8, Redis 7** — escrito e
  validado em 2026-12-01 (ver [setup-local](../../software/setup-local.md)). Sem object
  storage por decisão ([ADR-0023](../05-decisoes/adr.md#adr-0023)).
- ✅ `.env.example` e `.gitignore`.
- ✅ `uv` com `pyproject.toml` ([ADR-0016](../05-decisoes/adr.md#adr-0016)).
- ✅ FastAPI com `Settings`, `/healthz`, `/readyz`, OpenAPI em `/v1/docs`.
- ✅ SQLAlchemy async + Alembic, migração `0001` (workspaces, users, teams,
  memberships, credentials, api_keys, audit_log) — aplica, reverte e **sem
  divergência no `--autogenerate`**.
- ✅ Auth: login local por e-mail/senha (Argon2id) + chaves de API; sessão em
  cookie httpOnly assinado.
- ✅ Erros em Problem Details (RFC 9457) com `type` estável.
- ✅ Times como primeira entidade de catálogo, com auditoria em toda mutação —
  é o molde que agentes, bases, ferramentas, workflows e rotinas repetem.
- ✅ Worker Arq (job verificado ponta a ponta) e scheduler singleton com
  `pg_advisory_lock` (liderança verificada).
- ✅ Frontend: shell Backstage-like, tokens do design system, login, home com
  saúde das dependências, catálogo com placeholders por fase, tela de times
  funcional.
- ✅ `Makefile` com os comandos do dia a dia; tudo roda em Docker.
- ⏳ `ObjectStore` com adapters `local`/`s3` — chega em F2, com a ingestão.
- ⏳ CI (GitHub Actions / pipeline) — a definir junto com a hospedagem.
- FastAPI com `Settings` (pydantic-settings), `/healthz`, `/readyz`, OpenAPI.
- SQLAlchemy async + Alembic com a primeira migração (workspaces, users, teams,
  memberships, credentials).
- Worker Arq com job de exemplo; **scheduler próprio** singleton com `pg_advisory_lock` ([ADR-0015](../05-decisoes/adr.md#adr-0015)).
- ✅ Workspace `default` no seed; `workspace_id` em toda entidade
  ([ADR-0017](../05-decisoes/adr.md#adr-0017)).
- ⏳ OIDC entra em F1, quando o provedor de identidade for definido
  ([D-04](../05-decisoes/decisoes-pendentes.md#d-04)) — `users.password_hash` é
  nulável, então a troca não exige migração.
- CI: `ruff`, `mypy`, `pytest` com Postgres/Weaviate efêmeros (testcontainers).
- Shell do frontend (navegação, tema, cliente de API gerado do OpenAPI).

Aceite: **cumprido e verificado em execução** — ver
[setup-local § validação](../../software/setup-local.md). `docker compose up`
sobe tudo em ambiente limpo, login funciona, `GET /v1/teams` responde
autenticado, 18 verificações de API passam, job roda no worker, scheduler
assume liderança. Pendente: CI, que depende da hospedagem
([D-03](../05-decisoes/decisoes-pendentes.md#d-03)).

---

## F1 — Provedores, agentes e playground 🟡 **em andamento**

**Objetivo:** criar um agente pela UI e conversar com ele.
**Duração:** ~3 semanas.

Entregáveis:
- ✅ Camada `providers` com tipos canônicos, adapters **Anthropic** e
  **OpenRouter**, registry com cache invalidável, erros normalizados e
  **suíte de contrato compartilhada** (33 testes, sem rede).
- ⏳ Retry com backoff e fallback entre modelos — entra junto com o runtime.
- ✅ CRUD de `providers`/`models` em `Configurações → Provedores`, global ao
  workspace ([ADR-0011](../05-decisoes/adr.md#adr-0011)); sincronização de
  catálogo (OpenRouter público, Anthropic via `models.list()`); health check que
  valida credencial de verdade; dialog de impacto ao desabilitar; credenciais
  por referência com indicador de "resolve/não resolve".
- ⏳ **Chaves no `.env`** — as contas existem
  ([D-02](../05-decisoes/decisoes-pendentes.md#d-02)), mas
  `ANTHROPIC_API_KEY`/`OPENROUTER_API_KEY` seguem vazias. O `seed` já registra
  os dois provedores apontando para elas; o health check hoje responde
  `auth_failed`, com a mensagem correta.
- **Wizard de criação em 4 passos** ([ADR-0012](../05-decisoes/adr.md#adr-0012)):
  modelo primário obrigatório, fallbacks ordenados e validados por capacidade,
  configuração explícita, publicação exigindo execução no playground.
- CRUD de agentes + versões imutáveis + publish/revert + diff.
- Runtime single-agent: loop de tool calling, streaming, limites
  (`max_iterations`/`timeout`/`max_cost_usd`), ferramentas nativas (data/hora,
  calculadora, HTTP fetch).
- Persistência de `runs` e `spans` (nível básico) + cálculo de custo.
- API: `POST /v1/agents/{id}/invoke` com SSE.
- UI: catálogo de agentes, página de entidade (Visão geral, Configuração, Versões),
  **Playground** com streaming e inspetor de spans, lista de execuções.

Aceite: criar agente pela UI, publicar v1, conversar com streaming, ver o trace com
tokens e custo, invocar por API com API key, derrubar o provedor primário e observar o
fallback funcionando.

---

## F2 — Conhecimento (RAG) → **MVP**

**Objetivo:** agente que responde com base em documentos, com citação rastreável.
**Duração:** ~3 semanas.

Entregáveis:
- CRUD de KBs com modelo de embedding e política de chunking.
- Fontes **upload** (PDF, DOCX, XLSX, PPTX, MD, TXT, CSV, HTML) e **URL/sitemap**.
- Pipeline de ingestão no worker: extração → normalização → chunking → embedding →
  upsert no Weaviate, com progresso por documento, dedupe por `content_hash` e erro
  isolado por item.
- Provedor de embeddings **BGE-M3 local** via `fastembed` ([ADR-0021](../05-decisoes/adr.md#adr-0021)), com lote e retry; caminho de upgrade para Voyage documentado.
- Weaviate: coleção `Chunk` multi-tenant, UUID determinístico, upsert idempotente.
- Retrieval: busca híbrida com `alpha`, filtros de metadados, rerank opcional,
  montagem de contexto com orçamento de tokens, **citações**.
- Reindexação total sem downtime (tenant paralelo + troca de ponteiro).
- Prompt caching (Anthropic) para prefixo de sistema + contexto estável.
- UI: catálogo de KBs, abas Fontes/Documentos/**Testar busca**/Configuração; vínculo de
  KB no agente; citações clicáveis no playground.
- Templates de agente: "RAG Q&A", "extrator", "classificador".
- **`ai-hub seed-demo`**: workspace de demonstração idempotente e descartável
  ([ADR-0024](../05-decisoes/adr.md#adr-0024)) — ~40 documentos sintéticos em pt-BR,
  uma KB indexada, dois agentes e perguntas de verificação com trecho correto conhecido.

Aceite (sobre o workspace de demonstração, já que o caso real foi adiado —
[D-01](../05-decisoes/decisoes-pendentes.md#d-01)): `seed-demo` indexa os ~40
documentos com relatório de erros por item; a tela de teste de busca mostra scores
separados (vetor/BM25/rerank); para cada pergunta de verificação o agente responde
citando o **trecho esperado**, e o clique na citação abre aquele chunk; trocar o modelo
de embedding dispara reindexação e o agente continua funcionando durante o processo;
rodar `seed-demo` duas vezes não duplica nada.

---

## F3 — Ferramentas e MCP

**Objetivo:** agentes que agem em sistemas externos, com segurança.
**Duração:** ~2 semanas.

Entregáveis:
- Ferramenta HTTP genérica (templates de URL/header/body, allowlist de domínio).
- Importador OpenAPI → ferramentas por operação.
- Cliente MCP (stdio/HTTP/SSE): registrar servidor, descobrir e importar ferramentas.
- Cofre de segredos (env + Vault/AWS SM) com redaction em logs e spans.
- Aprovação humana: `approvals`, pausa/retomada do run, UI de fila, notificação.
- Saída estruturada por JSON Schema com `retry` no guardrail.
- Rate limit e timeout por ferramenta.
- UI: catálogo de ferramentas, aba **Testar**, "usada por", vínculo no agente com
  alias e política de aprovação.

Aceite: registrar ferramenta de escrita, agente tenta usá-la, run entra em
`awaiting_approval`, operador aprova em outra sessão, run retoma e conclui; a
credencial não aparece em nenhum log, span ou payload de run.

---

## F4 — Orquestração multiagente

**Objetivo:** agentes colaborando com topologia explícita e auditável.
**Duração:** ~3 semanas.

Entregáveis:
- **Agent-as-tool** (entrega mais cedo da fase, já destrava delegação).
- Modelo de `workflows` + compilador `definition` → grafo LangGraph com checkpointer
  no Postgres.
- Nós: `agent`, `tool`, `transform`, `condition`, `join`, `human_approval`, `loop`,
  `subworkflow`; paralelismo e fan-in.
- Templates: pipeline e supervisor (grupo fica para F7+).
- Barramento A2A (`bus_messages`) com intenção, `correlation_id`, deadline e budget
  herdado; contexto **por referência**.
- Handoff com `carry` declarado.
- Validação: detecção de ciclo, schemas de nó, referências existentes.
- Runs filhos (`parent_run_id`) e agregação de custo pela árvore.
- UI: canvas de workflow com painel de propriedades, validação antes de publicar,
  visualização do caminho percorrido na execução, grafo de dependências no catálogo.

Aceite: workflow supervisor com dois especialistas e uma aprovação humana roda
ponta a ponta; o grafo da execução mostra o caminho real; o run pausa na aprovação,
sobrevive a restart do worker e retoma do checkpoint; teto de passos/custo interrompe
um loop proposital.

---

## F5 — Rotinas e automação

**Objetivo:** o Hub trabalha sozinho.
**Duração:** ~2 semanas.

Entregáveis:
- Triggers: cron (com timezone, jitter, preview), webhook (HMAC, idempotência, schema
  de payload), evento interno (Redis Streams), manual com dry run.
- Scheduler com `FOR UPDATE SKIP LOCKED`, política de `catch_up` e evento
  `routine.missed`.
- Retry com backoff; concorrência `skip`/`queue`/`parallel`.
- Filas separadas: `routines`, `ingestion`, `evals`, `maintenance`.
- Ações pós-execução: webhook de saída (assinado, com retry e dead letter), Slack,
  e-mail, `kb_write`.
- Re-sync agendado de fontes de KB.
- SDK Python e endpoint compatível com OpenAI.
- UI: catálogo de rotinas, editor de trigger com `CronPicker`, heatmap de execuções,
  "executar agora"/"dry run".

Aceite: rotina cron diária executa um workflow, publica no Slack e grava o resultado em
uma KB; webhook reentregue duas vezes gera **um** run; derrubar o worker no meio faz a
rotina ser retomada com `attempt=2`.

---

## F6 — Observabilidade e custos

**Objetivo:** responder "o que aconteceu?" e "quanto custou?" sem abrir o banco.
**Duração:** ~2 semanas.

Entregáveis:
- Traces completos: todos os tipos de span com atributos padronizados; particionamento
  mensal de `spans`.
- `TraceWaterfall` + `SpanInspector` com **prompt cru enviado ao provedor** e chunks
  recuperados.
- Agregados materializados (`run_daily_metrics`) e endpoints `/v1/metrics/*`.
- Dashboards: custo por dia/modelo/time/agente, runs por status, p50/p95, erro por
  provedor, cache hit rate, consumo vs. orçamento.
- Budgets com bloqueio (402) e alertas.
- Replay de run; feedback 👍/👎 por resposta.
- Comparação A/B no playground.
- Exporter OTLP opcional.
- Política de retenção automatizada (job de `maintenance`).

Aceite: dado um run de workflow com 12 spans, é possível ver o prompt exato de cada
chamada, o custo por span, e explicar uma diferença de custo entre dois dias a partir
do dashboard; estourar um budget bloqueia a invocação com erro claro.

---

## F7 — Governança e avaliação

**Objetivo:** tornar o Hub auditável e a qualidade mensurável.
**Duração:** ~3 semanas.

Entregáveis:
- RBAC completo com módulo de política testável; RLS por `workspace_id`.
- `audit_log` append-only em todas as mutações + aba "histórico" na entidade.
- Guardrails: PII, tópicos, injeção de prompt, groundedness, frases proibidas.
- Classificação de dado por KB/ferramenta + bloqueio na publicação de combinação
  provedor×classificação não permitida.
- Retenção/anonimização configurável; endpoint de direito de exclusão.
- Evals: datasets, casos, "criar caso a partir de run", asserções (contém, regex,
  JSON Schema, similaridade, LLM-as-judge), eval runs por versão, comparação histórica.
- **Gate de publicação** por `pass_rate`.
- Métricas de RAG (faithfulness, context precision).
- Workflow tipo **grupo** (discussão) com critério de parada.
- Export/import de entidades em YAML (base para GitOps).
- Scorecards de maturidade no catálogo.

Aceite: `viewer` não consegue editar agente de outro time (negado na API, não só na
UI); dataset de 30 casos roda contra v7 e v8 e mostra a regressão; tentar publicar com
queda de `pass_rate` é bloqueado; guardrail de PII redige CPF na saída.

---

## F8 — Produção e hardening

**Objetivo:** operar com confiança.
**Duração:** ~2 semanas.

Entregáveis:
- Manifests/Helm: `api` (N), `worker` (M, por fila), `scheduler` (1).
- Postgres gerenciado com PITR; Weaviate replicado com backup; S3 com versionamento.
- Teste de restauração documentado; *runbook* de incidentes.
- Teste de carga (invokes concorrentes, ingestão grande) e tuning de pool/HNSW.
- Alertas de infraestrutura (fila crescendo, lag do scheduler, provedor degradado).
- Imagens sem root, `pip-audit` no CI, SBOM, revisão de segurança.
- Documentação de usuário e de operação; guia "criando seu primeiro agente".
- Integrações de consumo: widget embutível, bot de Slack, Hub como servidor MCP.

Aceite: restauração completa a partir de backup em ambiente limpo; teste de carga
dentro do SLO definido; nenhum achado crítico na revisão de segurança.

---

## Riscos e mitigações

| Risco | Impacto | Mitigação |
|---|---|---|
| Escopo grande demais; nada termina | alto | MVP fechado em F2; cada fase entrega valor isolado |
| Qualidade do RAG abaixo do esperado | alto | Tela de teste de busca desde F2; evals de retrieval; `alpha` e rerank ajustáveis |
| Custo de LLM fora de controle | médio | Limites por run desde F1; budgets em F6; prompt caching em F2 |
| Acoplamento a um provedor | médio | Camada `providers` + testes de contrato desde F1 |
| Multiagente vira complexidade sem ganho | médio | Agent-as-tool antes de workflows; antipadrões documentados; tetos obrigatórios |
| `spans` inflam o Postgres | médio | Particionamento + retenção curta de payloads desde F6 (schema já preparado em F1) |
| Divergência Postgres ↔ Weaviate | médio | UUID determinístico, upsert idempotente, job de reconciliação por contagem |
| Frontend ainda não decidido atrasa o backend | baixo | API é a fronteira; contrato OpenAPI primeiro, UI consome |

## Definição de pronto (por fase)

Uma fase só é considerada concluída quando:

1. Migrações Alembic aplicam e revertem (`upgrade`/`downgrade`) sem erro.
2. Testes de unidade e de integração cobrem o caminho feliz **e** os erros previstos.
3. Endpoints documentados no OpenAPI com exemplos.
4. Telas correspondentes têm estados de carregando/vazio/erro.
5. Spans e auditoria emitidos para as novas operações.
6. Critério de aceite da fase demonstrado em ambiente limpo (`docker compose up` a
   partir do zero).
