# Funcionalidades

Catálogo de capacidades do Hub por domínio. Cada item tem prioridade
(**P0** = MVP, **P1** = primeira versão completa, **P2** = evolução) e aponta a fase
do [roadmap](../04-roadmap/fases-implementacao.md).

---

## 1. Catálogo de entidades

O coração conceitual do Hub (herdado do Backstage): toda coisa que existe no Hub é uma
entidade registrada, com dono, ciclo de vida e página padronizada.

| # | Funcionalidade | Prio | Fase |
|---|---|---|---|
| 1.1 | Registro unificado de Agentes, KBs, Ferramentas, Workflows, Rotinas, Provedores, Times | P0 | 1 |
| 1.2 | Propriedade por time (`owner_team`) e visibilidade (privado/time/workspace) | P0 | 1 |
| 1.3 | Ciclo de vida explícito: `draft` → `published` → `deprecated` | P0 | 1 |
| 1.4 | Tags livres + filtros facetados (tipo, dono, tag, status, modelo) | P0 | 1 |
| 1.5 | Busca global (⌘K) sobre nome, descrição, tags e prompt | P1 | 1 |
| 1.6 | **Grafo de dependências**: quais agentes usam esta KB, qual rotina chama este workflow | P1 | 4 |
| 1.7 | Export/import de entidade como YAML (GitOps opcional) | P2 | 7 |
| 1.8 | Scorecards de maturidade (tem owner? tem evals? tem guardrails?) | P2 | 7 |

---

## 2. Agentes

| # | Funcionalidade | Prio | Fase |
|---|---|---|---|
| 2.1 | Wizard de criação em 4 passos; **modelo primário obrigatório**, fallbacks opcionais e ordenados, configuração explícita ([ADR-0012](../05-decisoes/adr.md#adr-0012)) | P0 | 1 |
| 2.2 | Editor de prompt com variáveis (`{{input}}`, `{{today}}`, `{{user.name}}`) | P0 | 1 |
| 2.3 | Versionamento imutável + changelog + diff entre versões | P0 | 1 |
| 2.4 | Publicar / reverter versão; rotinas podem fixar versão ou seguir a publicada | P0 | 1 |
| 2.5 | Vínculo com ferramentas (com alias e política de aprovação por ferramenta) | P1 | 3 |
| 2.6 | Vínculo com bases de conhecimento (top-k, filtros, estratégia por binding) | P0 | 2 |
| 2.7 | Playground: chat de teste, streaming, inspeção de tool calls e citações | P0 | 1 |
| 2.8 | Comparação A/B: mesma entrada, duas versões ou dois modelos, lado a lado | P1 | 6 |
| 2.9 | Saída estruturada por JSON Schema (com validação e retry) | P1 | 3 |
| 2.10 | Memória de conversa: janela, sumarização automática, memória de longo prazo | P1 | 4 |
| 2.11 | Limites por agente: `max_iterations`, `timeout`, `max_cost_usd` | P0 | 1 |
| 2.12 | Modelo de fallback em caso de erro/rate-limit do provedor | P1 | 1 |
| 2.13 | Clonar agente ("fork") como ponto de partida | P1 | 1 |
| 2.14 | Templates prontos (RAG Q&A, classificador, extrator, redator, roteador) | P1 | 2 |

---

## 3. Bases de conhecimento (RAG)

| # | Funcionalidade | Prio | Fase |
|---|---|---|---|
| 3.1 | Criar KB com modelo de embedding e política de chunking explícitos | P0 | 2 |
| 3.2 | Fonte **upload**: PDF, DOCX, XLSX, PPTX, MD, TXT, CSV, HTML, código | P0 | 2 |
| 3.3 | Fonte **URL / sitemap** com crawler (profundidade, allowlist, robots) | P0 | 2 |
| 3.4 | Fonte **Git** (repo, branch, globs) — ideal para documentação e código | P1 | 2 |
| 3.5 | Fonte **S3/MinIO**, **Google Drive**, **Confluence**, **Notion** | P2 | 5 |
| 3.6 | Fonte **SQL/API** (query parametrizada → documentos) | P2 | 5 |
| 3.7 | Pipeline de ingestão com progresso por documento e erros individuais | P0 | 2 |
| 3.8 | Deduplicação por `content_hash`; re-sync incremental | P1 | 2 |
| 3.9 | Re-sync agendado por fonte (cron) | P1 | 5 |
| 3.10 | Busca híbrida (vetor + BM25) com `alpha` ajustável | P0 | 2 |
| 3.11 | Rerank (cross-encoder via provedor) | P1 | 2 |
| 3.12 | **Citações rastreáveis**: resposta → chunk → documento → URI original | P0 | 2 |
| 3.13 | Explorador de KB: listar/buscar documentos, ver chunks, testar query | P0 | 2 |
| 3.14 | Reindexação total (ex.: troca de modelo de embedding) sem downtime | P1 | 2 |
| 3.15 | Filtros de metadados no retrieval (tags, fonte, data, idioma) | P1 | 2 |
| 3.16 | Controle de acesso por KB (quais agentes/times podem consultar) | P1 | 7 |
| 3.17 | Avaliação de retrieval: recall@k / MRR sobre dataset rotulado | P2 | 7 |

---

## 4. Ferramentas

| # | Funcionalidade | Prio | Fase |
|---|---|---|---|
| 4.1 | Ferramenta **HTTP** genérica (método, URL template, headers, body template) | P0 | 3 |
| 4.2 | Importar **OpenAPI/Swagger** → gerar ferramentas por operação | P1 | 3 |
| 4.3 | Cliente **MCP** (stdio/HTTP/SSE): registrar servidor e descobrir ferramentas | P1 | 3 |
| 4.4 | Ferramentas nativas: retrieval, HTTP fetch, calculadora, data/hora, SQL read-only | P0 | 1 |
| 4.5 | **Agent-as-tool**: expor um agente como ferramenta de outro | P1 | 4 |
| 4.6 | Teste isolado de ferramenta na UI (payload de exemplo → resposta) | P0 | 3 |
| 4.7 | Política de aprovação humana por ferramenta (`side_effect: write/destructive`) | P1 | 3 |
| 4.8 | Credenciais por ferramenta via cofre; nunca em texto claro | P0 | 3 |
| 4.9 | Rate limit e timeout por ferramenta | P1 | 3 |
| 4.10 | Sandbox para ferramenta Python (execução isolada, sem rede por padrão) | P2 | 7 |

---

## 5. Comunicação entre agentes

Detalhamento em [orquestração multiagente](../02-arquitetura/orquestracao-multiagente.md).

| # | Funcionalidade | Prio | Fase |
|---|---|---|---|
| 5.1 | Workflow **pipeline**: agentes em sequência, saída → entrada | P0 | 4 |
| 5.2 | Workflow **supervisor**: um roteador delega a especialistas e consolida | P1 | 4 |
| 5.3 | Workflow **grupo**: discussão multi-turno com critério de parada | P2 | 4 |
| 5.4 | Workflow **grafo**: nós com condições, paralelismo, join, loop com limite | P1 | 4 |
| 5.5 | **Handoff** com transferência de contexto explícita e auditável | P1 | 4 |
| 5.6 | Barramento A2A persistido (`bus_messages`) com `correlation_id` e deadline | P1 | 4 |
| 5.7 | Editor visual de workflow (canvas) + visualização da execução no grafo | P1 | 4 |
| 5.8 | Checkpoint e retomada de workflow (pausa para aprovação humana) | P1 | 4 |
| 5.9 | Contrato de mensagem tipado por nó (JSON Schema de entrada/saída) | P1 | 4 |
| 5.10 | Detecção de ciclo e teto global de passos/custo por execução | P0 | 4 |

---

## 6. Rotinas e automação

Detalhamento em [rotinas e triggers](../02-arquitetura/rotinas-e-triggers.md).

| # | Funcionalidade | Prio | Fase |
|---|---|---|---|
| 6.1 | Trigger **cron** com timezone e preview das próximas execuções | P0 | 5 |
| 6.2 | Trigger **webhook** (URL assinada, HMAC, idempotência) | P1 | 5 |
| 6.3 | Trigger **evento interno** (`kb.indexed`, `run.failed`, `agent.published`) | P1 | 5 |
| 6.4 | Trigger **manual** ("executar agora") com entrada ad-hoc | P0 | 5 |
| 6.5 | Template de entrada com variáveis e segredos referenciados | P1 | 5 |
| 6.6 | Retry com backoff exponencial + política de concorrência (skip/queue/parallel) | P0 | 5 |
| 6.7 | Ações pós-execução: webhook, e-mail, Slack, gravar em KB, abrir ticket | P1 | 5 |
| 6.8 | Histórico de execuções por rotina com filtro por status e duração | P0 | 5 |
| 6.9 | Pausar/retomar rotina; "dry run" sem efeitos colaterais | P1 | 5 |
| 6.10 | Fila dedicada por classe de trabalho (ingestão vs rotinas vs evals) | P1 | 5 |

---

## 7. Execuções e observabilidade

| # | Funcionalidade | Prio | Fase |
|---|---|---|---|
| 7.1 | Lista global de runs com filtros (tipo, status, dono, período, custo) | P0 | 1 |
| 7.2 | **Trace waterfall**: spans aninhados com duração, tokens e custo | P0 | 6 |
| 7.3 | Inspetor de span: prompt exato enviado, resposta, tool I/O, chunks recuperados | P0 | 6 |
| 7.4 | Custo por run / agente / time / rotina / modelo, com série temporal | P1 | 6 |
| 7.5 | Métricas: p50/p95 de latência, taxa de erro, iterações médias, cache hit | P1 | 6 |
| 7.6 | Alertas (erro acima do limiar, custo acima do orçamento, rotina atrasada) | P1 | 6 |
| 7.7 | Export OTLP para o stack de observabilidade existente | P2 | 6 |
| 7.8 | Replay de run (reexecutar com a mesma entrada e versão) | P1 | 6 |
| 7.9 | Feedback do usuário por resposta (👍/👎 + comentário) alimentando datasets | P1 | 6 |

---

## 8. Avaliação e qualidade

| # | Funcionalidade | Prio | Fase |
|---|---|---|---|
| 8.1 | Datasets de avaliação (casos com entrada, esperado, asserções) | P1 | 7 |
| 8.2 | Criar caso a partir de um run real (um clique no trace) | P1 | 7 |
| 8.3 | Asserções: contém/regex, JSON Schema, similaridade, LLM-as-judge | P1 | 7 |
| 8.4 | Execução de eval por versão de agente, com comparação histórica | P1 | 7 |
| 8.5 | **Gate de publicação**: bloquear publish se `pass_rate` cair | P2 | 7 |
| 8.6 | Métricas de RAG: *faithfulness*, *answer relevance*, *context precision* | P2 | 7 |

---

## 9. Governança, segurança e acesso

Detalhamento em [segurança e governança](../03-governanca/seguranca-governanca.md).

| # | Funcionalidade | Prio | Fase |
|---|---|---|---|
| 9.1 | Login via OIDC/SAML (Google, Entra ID) + sessão | P0 | 1 |
| 9.2 | API keys por usuário/serviço, com escopo e expiração | P0 | 1 |
| 9.3 | RBAC: `admin`, `platform`, `builder`, `operator`, `viewer` | P1 | 7 |
| 9.4 | Cofre de segredos (env/Vault/AWS SM) com rotação e `last_used_at` | P0 | 3 |
| 9.5 | Guardrails de entrada/saída: PII, moderação, tópicos proibidos, injeção de prompt | P1 | 7 |
| 9.6 | Orçamento (budget) por workspace/time/agente/rotina, com bloqueio | P1 | 6 |
| 9.7 | Trilha de auditoria imutável de toda mudança de configuração | P1 | 7 |
| 9.8 | Aprovação humana (*human-in-the-loop*) para ferramentas e publicações | P1 | 3 |
| 9.9 | Política de retenção/anonimização de payloads de runs | P1 | 7 |
| 9.10 | Flag "não treinar / não logar conteúdo" por agente (dados sensíveis) | P2 | 7 |

---

## 10. Provedores e modelos

Detalhamento em [provedores de LLM](../02-arquitetura/provedores-llm.md).

| # | Funcionalidade | Prio | Fase |
|---|---|---|---|
| 10.1 | Registrar provedor em `Configurações → Provedores`, **global para todo o workspace** ([ADR-0011](../05-decisoes/adr.md#adr-0011)) | P0 | 1 |
| 10.2 | Catálogo de modelos com contexto, capacidades e preço por Mtok | P0 | 1 |
| 10.3 | Sincronizar catálogo do OpenRouter automaticamente | P1 | 1 |
| 10.4 | Health check por provedor + status na UI + dialog de impacto ao desabilitar | P1 | 1 |
| 10.5 | Roteamento: fallback por erro, por custo ou por capacidade exigida | P1 | 1 |
| 10.6 | Provedor de embeddings independente do provedor de chat | P0 | 2 |
| 10.7 | Prompt caching (Anthropic) para prefixos grandes | P1 | 2 |
| 10.8 | Adicionar novo provedor sem alterar código de domínio (só adapter) | P0 | 1 |

---

## 11. Integrações de consumo

| # | Funcionalidade | Prio | Fase |
|---|---|---|---|
| 11.1 | API REST pública versionada + streaming SSE | P0 | 1 |
| 11.2 | SDK Python oficial | P1 | 5 |
| 11.3 | Endpoint compatível com OpenAI (`/v1/chat/completions`) por agente | P1 | 5 |
| 11.4 | Widget de chat embutível (iframe/script) | P2 | 8 |
| 11.5 | Bot de Slack / Teams apontando para um agente publicado | P2 | 8 |
| 11.6 | Expor um agente do Hub como **servidor MCP** para IDEs e outros clientes | P2 | 8 |
