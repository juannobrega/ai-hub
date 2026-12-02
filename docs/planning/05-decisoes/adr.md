# Decisões arquiteturais (ADRs)

## Convenção de registro

Toda decisão registra **quem decidiu** e **com base em quê**. Isso existe para que, meses
depois, seja possível distinguir uma escolha de produto (que só o dono pode rever) de
uma escolha técnica tomada por mim na ausência de instrução (que pode ser revista por
qualquer engenheiro com um argumento melhor).

| Campo | Significado |
|---|---|
| **Decisor** | `Juan Pablo (produto)` — definida pelo dono do produto · `Claude Opus 5` — tomada por mim, por ter certeza técnica suficiente, na ausência de instrução contrária |
| **Base da decisão** | O fator concreto que determinou a escolha. Se o fator mudar, a decisão deve ser reavaliada |
| **Status** | `aceita` (vale agora) · `proposta` (a confirmar na implementação) · `substituída` |

> **Nota sobre as decisões atribuídas a mim:** foram tomadas sob autorização explícita
> do dono do produto ("*pode ir tomando as decisões quando tiver 100% de certeza*",
> 2026-12-01). Nenhuma delas depende de informação que eu não tinha; as que dependiam
> estão em [decisões pendentes](decisoes-pendentes.md), não aqui.

## Índice

| ADR | Decisão | Decisor | Status |
|---|---|---|---|
| [0001](#adr-0001) | Backend em Python com FastAPI | Juan Pablo | aceita |
| [0002](#adr-0002) | Postgres fonte de verdade, Weaviate índice derivado | Juan Pablo + Claude Opus 5 | aceita |
| [0003](#adr-0003) | Camada de provedores própria, multi-provider | Juan Pablo + Claude Opus 5 | aceita |
| [0004](#adr-0004) | LangGraph só como máquina de estados | Claude Opus 5 | proposta |
| [0005](#adr-0005) | Versões de agente imutáveis, publicação explícita | Claude Opus 5 | aceita |
| [0006](#adr-0006) | Spans próprios como observabilidade primária | Claude Opus 5 | aceita |
| [0007](#adr-0007) | Segredos apenas por referência | Claude Opus 5 | aceita |
| [0008](#adr-0008) | Contexto A2A por referência, não por cópia | Claude Opus 5 | aceita |
| [0009](#adr-0009) | Tetos obrigatórios em toda execução | Claude Opus 5 | aceita |
| [0010](#adr-0010) | ~~Frontend postergado~~ | — | **substituída pela 0013** |
| [0011](#adr-0011) | Provedores são recurso global do workspace | Juan Pablo | aceita |
| [0012](#adr-0012) | Criação de agente: modelo obrigatório + fallback opcional | Juan Pablo + Claude Opus 5 | aceita |
| [0013](#adr-0013) | ~~Stack de frontend: Next.js + TS + Tailwind + shadcn/ui~~ | Claude Opus 5 | **substituída pela 0027** |
| [0014](#adr-0014) | ~~Design system próprio sobre Radix, com camada de tokens~~ | Claude Opus 5 | **substituída pela 0027** |
| [0015](#adr-0015) | Jobs com Arq e scheduler próprio (sem APScheduler) | Claude Opus 5 | aceita |
| [0016](#adr-0016) | `uv` para Python, `pnpm` para o frontend | Claude Opus 5 | aceita |
| [0017](#adr-0017) | Workspace único no MVP, com `workspace_id` modelado | Claude Opus 5 | aceita |
| [0018](#adr-0018) | UUIDv7 gerado na aplicação | Claude Opus 5 | aceita |
| [0019](#adr-0019) | ~~React Flow, CodeMirror 6 e Recharts~~ | Claude Opus 5 | **substituída pela 0027** |
| [0020](#adr-0020) | pt-BR único na v1, com estrutura de i18n | Claude Opus 5 | aceita |
| [0021](#adr-0021) | Embeddings com BGE-M3 local como padrão | Claude Opus 5 | aceita |
| [0022](#adr-0022) | Deploy via Coolify; o compose é o contrato | Juan Pablo | aceita |
| [0023](#adr-0023) | Filesystem em dev, S3-compatível em prod (sem MinIO) | Claude Opus 5 | aceita |
| [0024](#adr-0024) | Workspace de demonstração semeado | Claude Opus 5 | aceita |
| [0025](#adr-0025) | Segredo digitado na UI, cifrado no banco (emenda à 0007) | Juan Pablo | aceita |
| [0026](#adr-0026) | Cadeia de fallback ordenada entre modelos e provedores | Juan Pablo | aceita |
| [0027](#adr-0027) | Frontend no padrão do Lognix: Vite, CSS Modules, Radix | Juan Pablo | aceita |
| [0028](#adr-0028) | Agentes criados por pipeline, a partir de linguagem natural | Juan Pablo | aceita |
| [0029](#adr-0029) | Cada agente tem um chat próprio em `/a/{nome}` | Juan Pablo | aceita |
| [0030](#adr-0030) | Escopo reduzido: só criação de agentes e os agentes | Juan Pablo | aceita |

---

<a id="adr-0001"></a>
## ADR-0001 — Backend em Python com FastAPI

**Status:** aceita · **Decisor:** Juan Pablo (produto) · **Data:** 2026-12-01
**Base da decisão:** instrução direta do dono do produto — *"ferramenta madura de IA,
no caso python"*.

**Contexto.** O Hub precisa de SDKs de LLM, bibliotecas de parsing de documento,
clientes de vector store e frameworks de orquestração. Esse ecossistema é
substancialmente mais maduro em Python.

**Decisão.** Backend em Python 3.13 com FastAPI, Pydantic v2, SQLAlchemy 2.0 async e
Alembic. O frontend consome a API via OpenAPI.

> O *detalhamento* (FastAPI, Pydantic v2, SQLAlchemy async, Alembic) foi escolhido por
> **Claude Opus 5** com base em: necessidade de streaming SSE e I/O concorrente
> (favorece ASGI async), OpenAPI automático como insumo do cliente de frontend, e
> migrações versionadas como requisito de auditoria.

**Consequências.** Ganho de velocidade em tudo que é IA; necessidade de disciplina com
tipagem (`mypy` estrito) e com código async — nada de I/O bloqueante no event loop
(`run_in_executor` para parsing pesado de PDF). Dois ecossistemas de dependência
(Python + Node) para manter.

**Alternativas descartadas.** Node/TypeScript unificado com o frontend — menos atrito
de stack, ecossistema de IA mais pobre em parsing e avaliação. Go — ótimo
operacionalmente, ecossistema de IA insuficiente.

---

<a id="adr-0002"></a>
## ADR-0002 — Postgres como fonte de verdade; Weaviate como índice derivado

**Status:** aceita · **Decisor:** Juan Pablo (escolha das tecnologias) + Claude Opus 5
(papel de cada uma) · **Data:** 2026-12-01
**Base da decisão:** instrução direta — *"psql + weaviate"*. A divisão de
responsabilidades entre os dois foi definida por mim com base em: necessidade de FK,
transação e auditoria no catálogo (só o relacional entrega) **somada** ao risco
operacional de ter o índice vetorial como dado insubstituível.

**Contexto.** Precisamos de busca vetorial e também de catálogo relacional com chaves
estrangeiras, transações e auditoria. Uma única tecnologia para os dois seria mais
simples, porém pior em um dos lados.

**Decisão.** Postgres guarda catálogo, runs, spans **e o texto dos chunks**. Weaviate
guarda vetores e índice BM25. O índice é sempre reconstruível a partir do Postgres +
object storage. `chunks.weaviate_uuid` é determinístico (`uuid5(kb_id, chunk_id)`),
tornando o upsert idempotente.

**Consequências.** Possibilidade de divergência entre os dois → exige job de
reconciliação por contagem de tenant. Em troca: reindexação total é procedimento de
rotina, não incidente; backup do Weaviate deixa de ser crítico.

**Alternativas descartadas.** `pgvector` (um banco a menos, mas busca híbrida e
multi-tenancy menos maduras na escala pretendida); Qdrant/Milvus (equivalentes —
Weaviate já estava decidido pelo dono do produto).

---

<a id="adr-0003"></a>
## ADR-0003 — Camada de provedores própria, multi-provider desde o dia 1

**Status:** aceita · **Decisor:** Juan Pablo (requisito) + Claude Opus 5 (forma)
· **Data:** 2026-12-01
**Base da decisão:** instrução direta — *"deve ser permitido conectar vários
provedores, por hora vamos usar anthropic api, e openrouter"*. A forma (interface
própria em vez de biblioteca de agregação) foi decidida por mim com base em: a
contabilização de tokens/custo por span é funcionalidade central do produto
(ADR-0006) e exige controle fino do streaming, o que uma camada de terceiros esconde.

**Contexto.** Começamos com Anthropic e OpenRouter, e novos provedores entrarão. O
domínio não deve conhecer SDK de fornecedor.

**Decisão.** Interfaces `ChatProvider` / `EmbeddingProvider` / `RerankProvider` com
tipos canônicos de request, response e eventos de streaming. Adapters por provedor.
Suíte de **testes de contrato** executada contra todo adapter.

**Consequências.** Pequeno custo de tradução por adapter e risco de não expor recursos
muito específicos de um fornecedor — mitigado por `extra_body`/`attributes` para casos
pontuais (ex.: `cache_control` da Anthropic). Em troca, trocar modelo é configuração, e
fallback entre provedores é trivial.

**Alternativas descartadas.** LiteLLM — resolveria rápido, mas adiciona dependência
opinativa na camada mais crítica e dificulta controle de streaming, cache e contagem de
tokens. SDKs direto no domínio — acoplamento inaceitável.

---

<a id="adr-0004"></a>
## ADR-0004 — LangGraph apenas como máquina de estados da orquestração

**Status:** proposta · **Decisor:** Claude Opus 5 · **Data:** 2026-12-01
**Base da decisão:** o requisito de **pausar um workflow para aprovação humana e
retomá-lo horas depois, possivelmente em outro processo**, exige checkpointing
durável — a parte mais difícil e sujeita a bugs sutis de um orquestrador. LangGraph
entrega isso pronto com checkpointer em Postgres.

**Contexto.** Workflows multiagente precisam de estado, paralelismo, checkpointing e
pausa para aprovação humana.

**Decisão.** Usar LangGraph **somente** para compilar e executar o grafo, com
checkpointer no Postgres. Os nós são funções nossas (runtime de agente, executor de
ferramenta, avaliador de template). Não usamos `chat models` do LangChain — o acesso a
modelos permanece na camada de provedores (ADR-0003).

**Consequências.** Herdamos checkpointing e `interrupt/resume` prontos. Fica uma
dependência relevante no caminho de execução; mitigamos mantendo a `definition` em JSON
**nosso** e o compilador isolado — trocar o motor é reescrever o compilador, não os
workflows já criados pelos usuários.

**Alternativas descartadas.** Orquestrador próprio (controle total, custo alto, risco em
concorrência e retomada); Temporal (excelente em durabilidade, pesado operacionalmente
para o estágio atual); CrewAI/AutoGen (opinativos sobre como agentes devem conversar,
o que conflita com o modelo declarativo).

**Permanece `proposta` porque:** só a implementação do nó `human_approval` prova que o
`interrupt/resume` atende. Reavaliar se o compilador ficar mais complexo que um
orquestrador próprio.

---

<a id="adr-0005"></a>
## ADR-0005 — Versões de agente imutáveis, publicação explícita

**Status:** aceita · **Decisor:** Claude Opus 5 · **Data:** 2026-12-01
**Base da decisão:** prompt é código em produção. Sem versão imutável, é impossível
reproduzir um run antigo, comparar duas configurações (A/B) ou rodar avaliação por
versão — três funcionalidades já previstas no escopo.

**Contexto.** Mudança silenciosa em prompt de produção é incidente difícil de
diagnosticar.

**Decisão.** `agent_versions` é imutável. Editar cria/atualiza um rascunho; publicar é
ação explícita com diff. Runs gravam `subject_version`. Rotinas podem fixar versão ou
seguir a publicada.

**Consequências.** Mais cliques para o construtor e mais linhas na tabela (irrelevante
em volume). Em troca: diff, revert, comparação A/B, correlação exata entre resultado e
configuração, e evals por versão.

**Alternativas descartadas.** Mutação direta com histórico em auditoria — mais simples,
mas não permite reproduzir um run antigo com fidelidade.

---

<a id="adr-0006"></a>
## ADR-0006 — Spans próprios como modelo primário de observabilidade

**Status:** aceita · **Decisor:** Claude Opus 5 · **Data:** 2026-12-01
**Base da decisão:** depurar agente exige ver o prompt exato enviado, os chunks
recuperados e o I/O de ferramenta. Isso é **tela de produto**, não telemetria de
infraestrutura — e tela de produto não pode depender da disponibilidade e do modelo de
permissão de um SaaS terceiro.

**Contexto.** Ferramentas genéricas de APM não modelam chamada de LLM, retrieval e tool
call de forma útil.

**Decisão.** Tabelas `runs`/`spans` próprias, com atributos específicos por tipo de
span. Semântica compatível com OpenTelemetry e **exporter OTLP opcional** para o stack
existente.

**Consequências.** Crescimento rápido de dados → particionamento mensal e retenção
curta de payloads, com agregados permanentes. Em troca, o trace é recurso de produto
(UI, replay, criação de caso de eval), não só telemetria.

**Alternativas descartadas.** Langfuse/LangSmith — bons, mas prendem a função central do
produto a um terceiro e complicam RBAC e retenção por classificação de dado.

---

<a id="adr-0007"></a>
## ADR-0007 — Segredos apenas por referência

> **Emendada pela [ADR-0025](#adr-0025)** em 2026-12-02: o segredo passou a
> poder ser digitado na interface e guardado no banco, cifrado. A propriedade
> central — um dump do banco não revela credencial — foi preservada.

**Status:** aceita (parcialmente substituída) · **Decisor:** Claude Opus 5 · **Data:** 2026-12-01
**Base da decisão:** o Hub concentra credenciais de LLM e de sistemas internos num só
lugar, e expõe traces com payloads de ferramenta na UI. A combinação "credencial no
banco" + "payload visível na tela" é vazamento esperando acontecer.

**Decisão.** O Postgres guarda `{kind, backend, ref}`. O valor vive em
env/Vault/AWS SM. Resolução em memória com TTL curto; um `SecretRegistry` do processo
garante redaction em logs e spans; templates persistem `{{secret('x')}}`, nunca o valor.

**Consequências.** Dependência de um cofre em produção (em dev, backend `env`). Rotação
não toca nenhuma entidade. Nenhuma tela do Hub é capaz de exibir um segredo.

**Alternativas descartadas.** Cifrar no banco com chave da aplicação — simples, mas
concentra chave e dado cifrado no mesmo lugar e torna rotação dolorosa.

---

<a id="adr-0008"></a>
## ADR-0008 — Contexto A2A por referência, não por cópia

**Status:** aceita · **Decisor:** Claude Opus 5 · **Data:** 2026-12-01
**Base da decisão:** o custo de uma cadeia multiagente cresce de forma quadrática
quando cada hop recebe o histórico inteiro, e é exatamente aí que o orçamento de LLM
estoura sem erro aparente. Além disso, contexto copiado atravessa fronteira de domínio
sem verificação de permissão.

**Decisão.** Mensagens A2A trafegam `context_refs` (`chunk_id`, `run_id`, `doc_id`) e o
destinatário rehidrata o que precisa, com verificação de permissão na leitura. Handoff
declara explicitamente o que atravessa (`carry`). Intenção, deadline e budget viajam
com a mensagem.

**Consequências.** Mais trabalho de implementação (rehidratação e checagem de acesso).
Em troca: custo previsível, prompts enxutos, isolamento de contexto por padrão e um log
A2A legível.

**Alternativas descartadas.** Passar o histórico inteiro — mais simples e o que a
maioria dos frameworks faz; rejeitado pelo custo e pelo risco de vazamento.

---

<a id="adr-0009"></a>
## ADR-0009 — Tetos obrigatórios em toda execução

**Status:** aceita · **Decisor:** Claude Opus 5 · **Data:** 2026-12-01
**Base da decisão:** um agente em loop e uma rotina mal configurada gastam muito
dinheiro muito rápido **sem gerar erro** — a falha aparece na fatura, não no log. Um
limite que pode ser desativado não é limite.

**Decisão.** Todo run tem `max_iterations`, `timeout_s` e `max_cost_usd`, com defaults
no nível do workspace e **sem opção de "ilimitado"**. Budgets por escopo verificados
antes da chamada ao provedor.

**Consequências.** Alguns runs legítimos serão interrompidos e exigirão ajuste
consciente do limite — comportamento desejado: a interrupção aparece no trace com
motivo explícito.

---

<a id="adr-0010"></a>
## ADR-0010 — ~~Frontend desacoplado, decisão de framework postergada~~

**Status:** **substituída pela [ADR-0013](#adr-0013)** · 2026-12-01

O motivo original (design visual em elaboração externa, decisão de stack a ser tomada
depois) deixou de existir: o dono do produto transferiu a decisão de frontend — design
incluído — para mim em 2026-12-01. Ver ADR-0013 (stack) e ADR-0014 (design system).

Permanece válida **uma** cláusula da decisão original: *a API pública é a única
fronteira; nenhuma regra de domínio vive no frontend.*

---

<a id="adr-0011"></a>
## ADR-0011 — Provedores são recurso global do workspace

**Status:** aceita · **Decisor:** Juan Pablo (produto) · **Data:** 2026-12-01
**Base da decisão:** instrução direta — *"os provedores devem ser configurados na tela
de configurações, ficando disponíveis para todos os agentes/ferramentas"*.

**Contexto.** Havia duas formas possíveis de modelar credencial de LLM: por agente
(cada criador informa a sua) ou global por workspace (plataforma configura, todos
consomem).

**Decisão.** Provedores e credenciais de inferência são configurados **uma vez** em
`Configurações → Provedores`, por quem tem papel `platform` ou `admin`, e ficam
disponíveis para todos os agentes, ferramentas e bases de conhecimento do workspace.
Criar ou editar um agente **não** envolve credencial: envolve escolher um modelo de um
catálogo já habilitado.

**Consequências diretas no desenho:**

- `providers` e `models` são tabelas de escopo de workspace; `agent_versions.model_id`
  referencia `models`, nunca uma credencial. *(Já era assim no
  [modelo de dados](../02-arquitetura/modelo-de-dados.md) — esta ADR confirma a
  intenção e fecha a alternativa.)*
- O seletor de modelo na criação de agente lista apenas modelos **habilitados** de
  provedores **saudáveis**; modelo de provedor desabilitado aparece desabilitado com o
  motivo, em vez de desaparecer (evita o agente "quebrar sem explicação").
- Desabilitar um provedor é ação de alto impacto: a UI mostra **quantos agentes e
  rotinas serão afetados** antes de confirmar.
- Papel `builder` consome provedores, mas não os cria nem vê suas credenciais.

**Alternativa descartada.** Credencial por agente — daria autonomia a cada time, mas
multiplicaria chaves, inviabilizaria orçamento consolidado e tornaria a rotação de
chave uma caça a dezenas de entidades.

---

<a id="adr-0012"></a>
## ADR-0012 — Criação de agente: modelo obrigatório, fallback opcional, configuração explícita

> **Reposicionada pela [ADR-0028](#adr-0028)** em 2026-12-02: o wizard de
> quatro passos passa a ser a *visão avançada*, e o caminho principal é o
> pipeline em linguagem natural. As regras abaixo continuam valendo — agora
> como responsabilidade do pipeline.

**Status:** aceita (reposicionada) · **Decisor:** Juan Pablo (requisito) + Claude Opus 5 (detalhamento)
· **Data:** 2026-12-01
**Base da decisão:** instrução direta — *"para criar um agente deve ser escolhido um
modelo + modelo de fallback (caso haja fallback configurado). Deve ser setado a
configuração dele"*.

**Decisão.**

1. **Modelo primário é obrigatório** na criação. Não existe agente sem modelo — nem em
   rascunho (um rascunho sem modelo não é testável, e um agente não testável não tem
   valor nenhum em existir).
2. **Fallback é opcional e ordenado** (`fallback_model_ids` é lista, não campo único):
   zero, um ou vários, aplicados na ordem configurada.
3. **Configuração é explícita na criação**, com defaults visíveis e editáveis —
   `temperature`, `max_tokens`, `top_p`, `stop`, mais os tetos da ADR-0009.
4. O fluxo é um **wizard de 4 passos** com rascunho salvo a cada passo:
   `Identidade → Modelo e configuração → Instruções e contexto → Revisar e publicar`
   — especificado em [Frontend e UX §10](../01-produto/frontend-ux.md).

**Detalhamentos que decidi por conta própria** (o requisito não os cobria):

| Detalhe | Decisão | Base |
|---|---|---|
| Validação do fallback | Fallback deve suportar as mesmas capacidades exigidas pelo agente (tools, visão, janela mínima). A UI bloqueia combinação inválida na hora da escolha | Um fallback que não suporta tool calling transforma degradação em falha — pior que não ter fallback |
| Fallback de outro provedor | Permitido e **recomendado** (ex.: primário Anthropic direto, fallback do mesmo modelo via OpenRouter) | É o caso de uso que realmente protege: indisponibilidade costuma ser do provedor, não do modelo |
| Defaults de configuração | `temperature 0.2`, `max_tokens` = menor valor entre 4096 e o limite do modelo, `max_iterations 8`, `timeout 60s`, `max_cost_usd 0.50` | Agente corporativo erra mais por criatividade excessiva do que por falta dela; tetos baixos por padrão falham barato e visivelmente |
| Herança de default | Workspace define os defaults; o agente herda e pode sobrescrever, mostrando na UI o que é herdado e o que foi alterado | Permite endurecer política no workspace sem reeditar agente por agente |
| Publicação | Wizard pode terminar em "salvar rascunho" ou "publicar v1" — publicar exige ter passado pelo playground ao menos uma vez | Impede agente publicado nunca executado, que é a origem mais comum de incidente bobo |

**Consequências.** `agent_versions.model_id` é `NOT NULL` (já estava).
`fallback_model_ids` é `uuid[]` ordenado. O wizard é a entrada principal, mas o editor
completo (aba Configuração) continua existindo para iteração — wizard para criar,
editor para evoluir.

**Alternativa descartada.** Criação em uma tela única com tudo. Seria mais rápido para
quem já sabe, mas a criação de agente envolve quatro conceitos distintos (identidade,
inferência, contexto, publicação); misturá-los numa tela produz formulário intimidante
e configuração mal pensada. O editor de tela única existe depois, para quem já aprendeu.

---

<a id="adr-0013"></a>
## ADR-0013 — Stack de frontend: Next.js + TypeScript + Tailwind + shadcn/ui


> **Substituída pela [ADR-0027](#adr-0027)** em 2026-12-02: o frontend passou
> a seguir o padrão do Lognix (Vite, CSS Modules, Radix), por decisão de produto —
> dois produtos do mesmo dono com linguagens visuais diferentes custam mais que
> qualquer vantagem de framework.

**Status:** aceita · **Decisor:** Claude Opus 5 · **Data:** 2026-12-01
**Base da decisão:** transferência explícita da decisão pelo dono do produto —
*"o front desisti de fazer no design, então tá na sua mão também"*. Entre os candidatos
viáveis, pesaram quatro fatores concretos do nosso escopo:
**(a)** streaming SSE token a token no playground e nos traces exige controle fino de
estado assíncrono; **(b)** a UI é majoritariamente **densa e tabular** (catálogo,
traces, listas de documentos), não vitrine visual; **(c)** o cliente de API é **gerado
do OpenAPI**, o que favorece TypeScript de ponta a ponta; **(d)** é um produto interno
com equipe pequena — toda hora gasta em infraestrutura de UI é hora não gasta no Hub.

**Decisão.**

| Camada | Escolha |
|---|---|
| Framework | **Next.js 15+ (App Router)** em modo SPA-ish: Server Components para páginas de leitura, Client Components para playground, canvas e traces |
| Linguagem | **TypeScript** estrito |
| Estilo | **Tailwind CSS** + camada de tokens (ADR-0014) |
| Componentes | **shadcn/ui** (Radix UI por baixo) — copiados para o repo, não dependência opaca |
| Dados | **TanStack Query** + cliente gerado do OpenAPI (`openapi-typescript` + `openapi-fetch`) |
| Formulários | **React Hook Form** + **Zod** (schemas derivados do OpenAPI onde possível) |
| Tabelas | **TanStack Table** + virtualização (**TanStack Virtual**) |
| Streaming | `EventSource`/`fetch` + `ReadableStream` encapsulados em hooks próprios |
| Testes | **Vitest** + **Testing Library**; **Playwright** para os fluxos críticos |

**Consequências.** Equipe precisa de TypeScript (já necessário para consumir a API com
tipos). Next.js traz mais do que usamos — aceitamos o peso em troca de roteamento,
build e convenções resolvidos. Como o shadcn/ui é **copiado** para dentro do repo, o
design system (ADR-0014) é modificável sem fork de dependência.

**Alternativas descartadas.**

| Alternativa | Por que não |
|---|---|
| **Backstage de verdade** (plugins React/MUI) | Tentador pela semelhança conceitual, mas Backstage traz um modelo de catálogo e de plugins que teríamos de contornar; e o nosso catálogo já é o banco de dados, não um YAML em repositório |
| Vite + React Router (SPA puro) | Mais leve e suficiente; perdemos Server Components para as muitas páginas de leitura e teríamos de montar roteamento/build/SEO interno à mão |
| Remix / TanStack Start | Bons, menor massa de exemplos e de componentes prontos para UI densa |
| MUI / Ant Design | Componentes densos prontos, mas estética difícil de personalizar e bundle grande; ficaríamos com cara de "admin genérico" |
| Streamlit / Gradio (Python, uma stack só) | Elimina o Node, mas não entrega catálogo, canvas de grafo nem trace waterfall em qualidade de produto |

---

<a id="adr-0014"></a>
## ADR-0014 — Design system próprio sobre Radix, com camada de tokens


> **Substituída pela [ADR-0027](#adr-0027)** em 2026-12-02: o frontend passou
> a seguir o padrão do Lognix (Vite, CSS Modules, Radix), por decisão de produto —
> dois produtos do mesmo dono com linguagens visuais diferentes custam mais que
> qualquer vantagem de framework.

**Status:** aceita · **Decisor:** Claude Opus 5 · **Data:** 2026-12-01
**Base da decisão:** a decisão de design visual foi transferida para mim junto com a de
stack. O fator determinante é o **tipo de interface**: um portal de operação lido por
horas, com muita tabela, muito status e muito número. Isso pede densidade, tipografia
legível em tamanhos pequenos, e **cor reservada para significado** — não um tema
decorativo.

**Decisão.**

1. **Camada de tokens** em CSS custom properties (cor, espaço, raio, sombra, tipografia),
   consumida pelo Tailwind via `theme.extend`. Nenhum componente usa cor literal.
2. **Primitivos acessíveis do Radix** (via shadcn/ui) para tudo que tem comportamento:
   dialog, dropdown, tabs, tooltip, popover, combobox.
3. **Paleta semântica de status com 6 estados**, definida uma vez e usada em toda parte:
   neutro (`draft`/`queued`), esmeralda (`succeeded`/`published`/`ready`), azul-céu
   (`running`/`indexing`), âmbar (`awaiting_approval`/`stale`), vermelho
   (`failed`/`deprecated`) e **inativo** (`cancelled`/`archived`/`skipped`) — este
   último em neutro com ícone de bloqueio, e não em uma sexta cor, porque "não
   aconteceu, e está tudo bem" não deve disputar atenção com "precisa de você".
   Status **nunca** é comunicado só por cor — sempre ícone + rótulo.
4. **Cor de ação é única e distinta das de status:** índigo para a ação primária e para
   o foco; `running` usa azul-céu para não competir com o botão primário na mesma tela.
5. **Tipografia:** `Inter` para UI (ótima legibilidade em 12–14px, tabular numbers para
   colunas de número alinharem) e `JetBrains Mono` para prompt, JSON e IDs.
6. **Ícones:** `Lucide` — conjunto único, estilo consistente, tree-shakeable.
7. **Densidade:** linha de tabela de 36px como padrão, com modo compacto de 28px; a UI
   assume desktop ≥1280px como alvo primário.
8. **Tema claro e escuro** desde o início, derivados dos mesmos tokens.
9. **Dois níveis de ação:** uma única ação primária por tela; o resto é secundário ou
   fica no menu `⋯`.

**Consequências.** Exige disciplina: um componente novo começa pelos tokens, não por
uma cor escolhida na hora. Em troca, trocar a identidade visual depois é editar um
arquivo de tokens, e a acessibilidade (contraste, foco, teclado) é herdada do Radix em
vez de reimplementada.

**Alternativa descartada.** Adotar um tema pronto (ex.: tema padrão do MUI ou um
template de admin). Entrega mais rápido, mas o resultado teria densidade e semântica de
status erradas para este produto, e personalizar depois custaria mais que começar com
tokens.

**Especificação completa:** [design system](../01-produto/design-system.md).

---

<a id="adr-0015"></a>
## ADR-0015 — Jobs com Arq e scheduler próprio (sem APScheduler)

**Status:** aceita · **Decisor:** Claude Opus 5 · **Data:** 2026-12-01
**Base da decisão:** resolve uma **inconsistência real** entre dois documentos desta
pasta — a arquitetura citava APScheduler enquanto o doc de rotinas já descrevia um
scheduler próprio com `pg_advisory_lock` e `FOR UPDATE SKIP LOCKED`. Escolhi o segundo
porque `routines.next_run_at` **já é** o estado do agendamento: adicionar APScheduler
criaria um segundo armazenamento de agenda, e dois lugares guardando "quando isso roda"
divergem — é só questão de tempo.

**Decisão.**

- **Execução de jobs:** `Arq` (Redis), filas separadas por classe de trabalho
  (`routines`, `ingestion`, `evals`, `maintenance`).
- **Agendamento:** processo `scheduler` próprio, singleton por `pg_advisory_lock`, que a
  cada 10 s seleciona rotinas vencidas com `FOR UPDATE SKIP LOCKED`, enfileira e
  recalcula `next_run_at`. Cálculo de cron com `croniter` + `zoneinfo` (timezone e
  horário de verão corretos).
- O scheduler **não executa nada**: só enfileira. Toda execução é do worker.

**Consequências.** ~150 linhas de código nossas em vez de uma dependência — e são 150
linhas que precisam de teste de concorrência (duas réplicas, rotina vencida, exatamente
um disparo). Em troca: uma única fonte de verdade da agenda, política de `catch_up`
sob nosso controle e preview de próximas execuções calculado com a mesma biblioteca que
o scheduler usa (a UI nunca mente sobre quando a rotina vai rodar).

**Alternativas descartadas.** APScheduler com jobstore no Postgres (segundo estado de
agenda, como explicado); Celery + beat (mais maduro, mas síncrono por natureza e beat é
igualmente singleton, sem ganho); cron do sistema operacional (sem visibilidade na UI,
sem retry, sem auditoria).

**Ação:** `arquitetura.md` corrigido para refletir esta decisão.

---

<a id="adr-0016"></a>
## ADR-0016 — `uv` para Python, `pnpm` para o frontend

**Status:** aceita · **Decisor:** Claude Opus 5 · **Data:** 2026-12-01
**Base da decisão:** CI roda a cada commit e sobe Postgres/Weaviate efêmeros; tempo de
resolução de dependência entra no ciclo de feedback de todo mundo. `uv` resolve e
instala em segundos, gera lockfile determinístico e substitui `pip`, `virtualenv` e
`pip-tools` de uma vez. `pnpm` pelo mesmo motivo no lado Node, com store compartilhado.

**Decisão.** `uv` com `pyproject.toml` + `uv.lock` (um projeto por app, workspace do
`uv` na raiz). `pnpm` com workspace para o frontend. Versão de Python fixada em
`.python-version`; versão de Node em `.nvmrc`. Lockfiles **commitados**.

**Consequências.** Ferramenta relativamente nova no ecossistema Python — mitigado pelo
fato de ser compatível com `pyproject.toml` padrão, o que torna a saída trivial.

**Alternativa descartada.** Poetry — maduro e conhecido, porém resolução sensivelmente
mais lenta e histórico de atrito com PEP 621.

---

<a id="adr-0017"></a>
## ADR-0017 — Workspace único no MVP, com `workspace_id` modelado desde o início

**Status:** aceita · **Decisor:** Claude Opus 5 · **Data:** 2026-12-01
**Base da decisão:** o escopo declarado ([visão geral](../01-produto/visao-geral.md))
é plataforma **interna**, com multi-tenancy como organização interna e não como
isolamento de clientes. Retrofitar `workspace_id` em 25 tabelas depois é das migrações
mais dolorosas que existem; já criar a UI de troca de workspace é esforço sem
beneficiário hoje.

**Decisão.** Coluna `workspace_id` presente em toda entidade de catálogo desde a
primeira migração, com um workspace `default` criado no seed. A UI **não** expõe troca
de workspace na v1 (o seletor existe no shell, desabilitado, com um único item). RLS
por `workspace_id` entra em F7 como segunda barreira.

**Consequências.** Todo repositório filtra por workspace desde o início — custo zero,
hábito correto formado. Habilitar multi-workspace depois é trabalho de UI e de
permissão, não de schema.

**Alternativa descartada.** Não modelar workspace agora — mais simples hoje, migração
grande e arriscada depois.

---

<a id="adr-0018"></a>
## ADR-0018 — UUIDv7 gerado na aplicação

**Status:** aceita · **Decisor:** Claude Opus 5 · **Data:** 2026-12-01
**Base da decisão:** `runs` e `spans` são tabelas de alta inserção consultadas quase
sempre por ordem temporal. UUIDv4 como PK fragmenta o índice B-tree e degrada a
inserção; `bigserial` resolveria isso mas obriga o servidor a atribuir o id, o que
atrapalha montar uma árvore de spans em memória antes de persistir.

**Decisão.** PK `uuid` em todas as tabelas, com valores **UUIDv7** gerados na aplicação
(ordenáveis por tempo de criação). Exceção: `audit_log` usa `bigserial` por ser
append-only e nunca referenciada por FK.

**Consequências.** Dependência de uma biblioteca de UUIDv7 (`uuid-utils` ou
equivalente) até a stdlib do Python oferecer `uuid7`. Ganho: ids geráveis no cliente,
locality temporal no índice e ordenação grosseira grátis.

**Alternativa descartada.** UUIDv4 (fragmentação de índice); `bigserial` em todas as
tabelas (ids sequenciais expostos em URL revelam volume, e id atribuído pelo servidor
complica a construção de traces).

---

<a id="adr-0019"></a>
## ADR-0019 — React Flow, CodeMirror 6 e Recharts


> **Substituída pela [ADR-0027](#adr-0027)** em 2026-12-02: o frontend passou
> a seguir o padrão do Lognix (Vite, CSS Modules, Radix), por decisão de produto —
> dois produtos do mesmo dono com linguagens visuais diferentes custam mais que
> qualquer vantagem de framework.

**Status:** aceita · **Decisor:** Claude Opus 5 · **Data:** 2026-12-01
**Base da decisão:** três telas do escopo não são construíveis com componentes
genéricos — canvas de workflow, editor de prompt/JSON e gráficos de custo. Escolhi em
cada caso o componente mais específico para a tarefa, com peso de bundle aceitável
porque todos são carregados sob demanda (`dynamic import`), não no shell.

**Decisão.**

| Necessidade | Escolha | Por quê |
|---|---|---|
| Canvas de workflow (nós, arestas, pan/zoom, propriedades) | **React Flow** | Padrão de fato; entrega arraste, conexão, minimapa e layout com nós customizados — exatamente o escopo do editor de workflow e da visualização da execução |
| Editor de prompt, JSON Schema e templates | **CodeMirror 6** | Modular e leve (~1/5 do Monaco), suporta realce, dobra, lint de JSON e *decorations* para destacar variáveis `{{...}}` no prompt |
| Gráficos de custo, latência e volume | **Recharts** | Declarativo em React, suficiente para série temporal, barra empilhada e sparkline; sem curva de d3 |
| Grafo de dependências do catálogo | **React Flow** com layout `dagre` | Reaproveita o canvas já presente em vez de somar uma segunda biblioteca de grafo |

**Consequências.** Três dependências de UI relevantes. Mitigação: cada uma é carregada
só na rota que a usa, e todas ficam encapsuladas em componentes nossos
(`GraphCanvas`, `CodeEditor`, `Chart`) — trocar qualquer uma é mexer em um arquivo.

**Alternativas descartadas.** Monaco (poderoso, pesado demais para editar um prompt);
`d3` direto (controle total, custo de manutenção alto para gráficos simples);
Cytoscape (forte em análise de grafo, fraco em edição interativa);
`visx` (ótimo, mas exige montar cada gráfico do zero).

---

<a id="adr-0020"></a>
## ADR-0020 — pt-BR como idioma único na v1, com estrutura de i18n

**Status:** aceita · **Decisor:** Claude Opus 5 · **Data:** 2026-12-01
**Base da decisão:** toda a comunicação do produto e esta documentação estão em
português, e o público é interno. Traduzir desde já seria custo sem demanda. Mas
*hardcodar* string em componente é a decisão que mais dói reverter, porque espalha por
centenas de arquivos.

**Decisão.** Interface em **pt-BR**, com todas as strings em arquivos de mensagem desde
o primeiro componente (chave + valor), e formatação de data, número e moeda via
`Intl`. Nenhum segundo idioma é traduzido na v1.

**Consequências.** Pequeno overhead de indireção nas strings. Adicionar inglês depois é
acrescentar um arquivo de mensagens, não varrer o código. Mensagens de **erro de API**
seguem em formato neutro (`type` estável + `detail` em pt-BR), para que integrações não
dependam de texto traduzido.

---

<a id="adr-0021"></a>
## ADR-0021 — Embeddings com BGE-M3 local como padrão

**Status:** aceita · **Decisor:** Claude Opus 5 · **Data:** 2026-12-01
**Base da decisão:** o dono do produto confirmou ter contas Anthropic e OpenRouter e
que **não há restrição** sobre qual provedor pode receber dado interno
([D-02](decisoes-pendentes.md#d-02)). Isso eliminou a única variável que eu não tinha,
e a escolha passou a ser técnica. O fator de desempate: **nenhum dos dois provedores
disponíveis oferece embeddings** — Anthropic não tem API de embedding e OpenRouter
cobre apenas chat. Qualquer opção de nuvem exigiria abrir uma **terceira** conta.

**Decisão.** Modelo de embedding padrão do workspace: **BGE-M3** servido localmente via
`fastembed` (ONNX, CPU), 1024 dimensões, multilíngue com bom desempenho em português.
Registrado como um `provider` de `kind=local` no catálogo, igual a qualquer outro — a
camada de provedores da [ADR-0003](#adr-0003) não distingue local de remoto.

**Consequências.**

- `docker compose up` + `uv sync` dá RAG funcionando sem **nenhuma** chave de API no
  caminho de ingestão. Diminui o atrito do F2 e permite desenvolver offline.
- Consome CPU e ~2 GB de RAM no worker durante a ingestão. Em volume de piloto
  (milhares de chunks) é irrelevante; em dezenas de milhares, a ingestão fica mais
  lenta que com API — e é aí que a decisão deve ser reavaliada.
- Nenhum documento interno sai da infraestrutura durante a indexação. Não era
  exigência, mas é propriedade desejável que vem de graça.

**O que torna reversível.** Trocar embedding é alterar `knowledge_bases.embedding_model_id`
e reindexar, com tenant paralelo e troca atômica — procedimento já previsto em F2. O
custo de errar é uma reindexação, não uma migração.

**Caminho de upgrade documentado.** Se o retrieval decepcionar na tela de teste de
busca: **Voyage** (`voyage-3.5`) é a primeira opção, por ser a mais forte em RAG e já
ter módulo correspondente no Weaviate; **OpenAI** (`text-embedding-3-large`) é a
segunda. Ambas exigem conta nova — e a tela de teste de busca existe justamente para
que essa decisão seja tomada com evidência, não por intuição.

**Alternativas descartadas agora.** Voyage e OpenAI como padrão: melhores em qualidade
provável, porém exigem terceira conta e chave antes de a primeira ingestão existir —
atrito desproporcional para um ganho que ainda não foi medido.

---

<a id="adr-0022"></a>
## ADR-0022 — Deploy em servidor próprio via Coolify; o compose é o contrato

**Status:** aceita · **Decisor:** Juan Pablo (produto) · **Data:** 2026-12-01
**Base da decisão:** instrução direta — *"vai ser num servidor usando o Coolify como
manager de deploy... mas não vamos nos preocupar com isso, apenas criar o docker
compose"*.

**Decisão.** Implantação em **servidor próprio gerenciado por Coolify**. *Qual* servidor
e o dimensionamento permanecem abertos ([D-03](decisoes-pendentes.md#d-03)) e só
importam em F8.

**Por que isso não é "só deploy".** O Coolify implanta a partir de um arquivo
`docker-compose`. Logo o compose não é conveniência de desenvolvimento: é **o artefato
de implantação**. Isso impõe restrições reais ao arquivo, que apliquei desde já:

| Restrição | Motivo |
|---|---|
| Toda persistência em **volume nomeado**, nunca bind mount de host | Bind mount de caminho local não sobrevive ao modelo de deploy do Coolify |
| Toda configuração por **variável de ambiente**, sem valor embutido | É assim que o Coolify injeta segredos; e combina com a [ADR-0007](#adr-0007) |
| Variável obrigatória declarada como `${VAR:?mensagem}` | Falha no `docker compose config`, antes de subir meio ambiente — vale tanto em dev quanto em deploy |
| **Healthcheck** em todo serviço que o suporte | O Coolify usa healthcheck para decidir se a implantação deu certo |
| Portas publicadas **configuráveis**, nunca fixas | Em produção o proxy do Coolify fica na frente; publicar porta fixa conflita |
| Sem serviço de proxy, TLS ou certificado no compose | O Coolify já faz isso; duplicar criaria dois donos do mesmo problema |

**Consequências.** Um único `docker-compose.yml` serve dev e deploy, com diferença
apenas no `.env` — menos divergência entre ambientes. Em troca, não podemos usar
recursos de compose que o Coolify não suporta (`profiles` com semântica de build,
`extends` entre arquivos), e backup do Postgres precisa ser configurado **no Coolify**,
não no compose.

**Fora de escopo agora**, por instrução explícita: pipeline, domínio, TLS,
dimensionamento. Os serviços da aplicação (`api`, `worker`, `scheduler`, `web`) entram
no compose em F0, quando o código existir.

---

<a id="adr-0023"></a>
## ADR-0023 — Arquivos brutos: adapter de filesystem em dev, S3-compatível em produção

**Status:** aceita · **Decisor:** Claude Opus 5 · **Data:** 2026-12-01
**Base da decisão:** eu havia planejado MinIO no compose. Ao verificar as imagens antes
de escrever o arquivo, encontrei **evidência concreta que mudou a decisão**:
`minio/minio` e `minio/mc` respondem **HTTP 401 a pull anônimo** no Docker Hub, e a
listagem de tags vem vazia tanto no Docker Hub quanto no quay.io (verificado em
2026-12-01). Uma dependência que exige login para `docker compose up` é atrito para
todo mundo que clonar o repositório — e o critério de aceite do F0 é justamente
*"`docker compose up` sobe tudo em ambiente limpo"*.

**Decisão.**

1. Interface única `ObjectStore` com dois adapters: **`local`** (volume de filesystem,
   padrão em desenvolvimento) e **`s3`** (qualquer endpoint S3-compatível, produção).
2. **Nenhum serviço de object storage no compose de desenvolvimento.** Três serviços
   (Postgres, Weaviate, Redis) sobem rápido e sem autenticação de registro.
3. A escolha do serviço S3 de produção fica junto com a do servidor
   ([D-03](decisoes-pendentes.md#d-03)). Candidato verificado: **Garage** (`dxflrs/garage`,
   v2.6.0, pull anônimo funcionando) — leve, self-hosted, S3-compatível. SeaweedFS
   também está acessível. MinIO continua possível **com** login no registro.

**Consequências.** O caminho S3 não é exercitado em desenvolvimento — risco real,
mitigado por testes de integração do adapter `s3` contra um container Garage efêmero
(testcontainers) no CI, em vez de um serviço permanente no compose. O Postgres continua
sendo a fonte de verdade do **texto** dos chunks ([ADR-0002](#adr-0002)), então uma
falha de object storage impede reingestão a partir do arquivo original, mas **não**
impede o RAG de funcionar nem a reindexação.

**Alternativas descartadas.** MinIO no compose (o 401 anônimo é o impedimento, e exigir
`docker login` no primeiro passo do onboarding é pior que não ter o serviço); Garage no
compose agora (precisa de bootstrap de *layout* em vários passos, o que quebra o
`docker compose up` de um comando); só filesystem, sem adapter S3 (não escala para
múltiplas réplicas de worker, que precisam ver os mesmos arquivos).

---

<a id="adr-0024"></a>
## ADR-0024 — Workspace de demonstração semeado, na ausência de caso piloto

**Status:** aceita · **Decisor:** Claude Opus 5 · **Data:** 2026-12-01
**Base da decisão:** o dono do produto adiou deliberadamente a escolha do caso de uso
piloto — *"não sei ainda, vou decidir quando ver o app"*
([D-01](decisoes-pendentes.md#d-01)). A escolha é legítima, mas invalida critérios de
aceite que eu havia escrito em termos de conteúdo real (*"subir 50 PDFs e o agente
responde citando o trecho correto"*). Uma fase sem critério verificável é uma fase que
não termina.

**Decisão.** O Hub inclui um **workspace de demonstração** criado por comando
(`ai-hub seed-demo`), com conteúdo sintético em português:

| Semeado | Conteúdo |
|---|---|
| Documentos | ~40 documentos sintéticos (política de viagens, manual de produto, FAQ, procedimento de atendimento) em PDF, DOCX, Markdown e HTML — cobrindo cada extrator |
| Base de conhecimento | `demo-politicas`, indexada, com perguntas de verificação cujo trecho correto é conhecido |
| Agentes | `demo-suporte` (RAG com citação) e `demo-classificador` (saída estruturada) |
| Ferramentas | uma de leitura (HTTP) e uma de escrita (exige aprovação) |
| Workflow | pipeline de duas etapas + um nó de aprovação humana |
| Rotina | uma cron diária desabilitada, para exercitar a tela sem disparar nada |
| Dataset de eval | 20 casos com resposta esperada, para a fase F7 |

**Propriedades obrigatórias:** idempotente (rodar duas vezes não duplica), descartável
(`seed-demo --reset` remove tudo), isolado no workspace `demo`, e **nunca** semeado
automaticamente em produção — só por comando explícito.

**Consequências.**

1. Cada fase recupera critério de aceite verificável sem depender de D-01: os 40
   documentos substituem os "50 PDFs reais", e as perguntas de verificação dão uma
   medida de qualidade de retrieval desde F2.
2. A primeira coisa que o dono do produto vê ao abrir o app é um Hub **povoado** — que é
   exatamente a condição que ele colocou para escolher o caso real.
3. O dataset de eval sintético permite construir F7 antes de existir conteúdo real.
4. Custo: produzir conteúdo sintético crível em português é trabalho real (estimo um
   dia). Assumo esse custo porque ele se paga em todas as fases seguintes, e porque
   conteúdo sintético ruim (lorem ipsum) não exercita RAG — chunking e busca híbrida só
   revelam problema com texto que tenha estrutura e vocabulário de verdade.

**Alternativa descartada.** Esperar o caso real para só então validar F2. Deixaria duas
fases sem critério de aceite por tempo indeterminado, e inverteria a ordem pedida: o
dono do produto quer ver o app para decidir o caso, não decidir o caso para ver o app.

---

<a id="adr-0025"></a>
## ADR-0025 — Segredo digitado na interface e guardado cifrado no banco

**Status:** aceita · **Decisor:** Juan Pablo (produto) · **Data:** 2026-12-02
**Base da decisão:** instrução direta — *"o provider deve ser configurado na
própria UI... sem ser via env e salvo no banco"*.

**Emenda à [ADR-0007](#adr-0007).** Aquela decisão foi minha, e dizia que o
banco guardaria apenas referências. O dono do produto decidiu o contrário, pelo
motivo certo: exigir acesso ao servidor e um *deploy* para cadastrar uma chave
torna a tela de provedores decorativa.

**Minha ressalva, registrada e superada:** segredo no banco amplia o impacto de
um vazamento de dump. Levantei isso e a decisão foi mantida — como deve ser,
é escolha de produto.

**Decisão.** O valor pode ser digitado na interface e guardado no banco,
**cifrado com AES-GCM** por chave derivada de `APP_SECRET_KEY` via HKDF-SHA256.
A `APP_SECRET_KEY` continua fora do banco. Cada registro guarda:

| Campo | Para quê |
|---|---|
| `secret_ciphertext`, `secret_nonce` | O valor, cifrado e autenticado |
| `key_id` | Impressão digital da chave que cifrou — `APP_SECRET_KEY` trocada produz erro claro em vez de bytes sem sentido |
| `hint` | Prefixo e últimos 4 caracteres, para conferir *qual* chave foi configurada |

O backend `env` continua disponível para quem preferir cofre externo; `db` é o
padrão.

**O que foi preservado da ADR-0007.** A propriedade que mais importa continua
valendo: **um dump do Postgres, sozinho, não revela credencial nenhuma**.
Nenhum endpoint devolve o valor, nenhum schema o expõe, e o registro de
auditoria guarda o `hint`, nunca o segredo.

**Consequências.**

- Perder a `APP_SECRET_KEY` inutiliza todas as credenciais guardadas — elas
  precisam ser redigitadas. É o custo de não ter cofre externo, e está
  documentado na tela.
- Rotação da chave de cifragem exige recifrar os registros. O `key_id` existe
  para que uma futura rotina de rotação saiba o que falta.
- Verificado em execução: texto claro ausente do ciphertext, alteração de um
  byte recusada pela autenticação do AES-GCM, `key_id` divergente rejeitado com
  mensagem acionável.

**Alternativa descartada.** Guardar em texto claro, que seria a leitura literal
de "salvo no banco". Rejeitada porque o requisito é *configurar pela UI*, e a
cifragem atende isso sem custo perceptível para quem usa.

---

<a id="adr-0026"></a>
## ADR-0026 — Cadeia de fallback ordenada entre modelos e provedores

**Status:** aceita · **Decisor:** Juan Pablo (produto) · **Data:** 2026-12-02
**Base da decisão:** instrução direta — *"todos os providers deve ser possível
adicionar mais de um modelo no provedor, colocando a ordem de chamada... se o
haiku falhar ele chama o sonnet, falhar, ele vai para outro provider"*.

**Decisão.** A cadeia é **global e ordenada**, montada de duas colunas:

```
providers.priority      ordem entre provedores (menor tenta primeiro)
models.fallback_order   ordem dentro do provedor (1 tenta primeiro)
```

Esgotados os modelos de um provedor, a execução passa ao provedor seguinte.
Modelo sem `fallback_order` fica fora da cadeia: continua escolhível a dedo por
um agente, mas não entra na sequência automática.

**Política de erro — a parte que exige julgamento.** Nem toda falha justifica
trocar de candidato:

| Vale trocar | Por quê |
|---|---|
| `rate_limited`, `overloaded`, `timeout`, `upstream_error` | Transitório: outro caminho pode responder |
| `context_length_exceeded` | O próximo candidato pode ter janela maior |
| `auth_failed` | Cada provedor tem credencial própria |
| `model_not_found` | O modelo pode ter sido retirado só ali |

| **Não** vale trocar | Por quê |
|---|---|
| `invalid_request` | Bug nosso (schema de ferramenta, parâmetro inválido): repetir em outro modelo dá o mesmo erro e só gasta dinheiro |
| `content_filtered` | Decisão de política, não indisponibilidade |

Dentro de cada candidato há retry com backoff exponencial e jitter, respeitando
`Retry-After` quando o provedor o envia.

**Regra do ponto sem volta (streaming).** O fallback só acontece **enquanto
nada de conteúdo foi emitido**. Depois do primeiro token ou da primeira chamada
de ferramenta, trocar de modelo produziria uma resposta costurada de dois
modelos diferentes — pior que um erro honesto, e impossível de depurar depois.
A partir dali o erro sobe.

**Visibilidade.** Toda tentativa vira um registro (`Attempt`) com candidato,
número da tentativa, duração e erro. Fallback invisível é fallback perigoso:
sem o registro, ninguém percebe que o provedor primário está fora há uma
semana.

**Consequências.** A tela de provedores precisa mostrar a cadeia **resolvida**,
e marcar os passos que seriam pulados (credencial que não resolve) — senão
promete uma rede de segurança que a execução não tem. O preview usa o mesmo
código da execução, para que as duas não divirjam.

---

<a id="adr-0027"></a>
## ADR-0027 — Frontend segue o padrão do Lognix: Vite, CSS Modules e Radix

**Status:** aceita · **Decisor:** Juan Pablo (produto) · **Data:** 2026-12-02
**Base da decisão:** instrução direta — *"gostaria que nosso front seguisse
esse padrão desse aqui /Users/juanpablo/Documents/Github/lognix/frontend"*, e
depois *"se der copia exatamente essa aparência"*.

**Substitui as [ADR-0013](#adr-0013), [ADR-0014](#adr-0014) e
[ADR-0019](#adr-0019)**, que eram minhas e escolhiam Next.js, Tailwind e
shadcn/ui. A razão de produto é mais forte que o meu critério técnico: o dono
mantém dois produtos, e duas linguagens visuais diferentes custam mais do que
qualquer vantagem de framework.

**Decisão.**

| Camada | Antes (minha escolha) | Agora |
|---|---|---|
| Framework | Next.js 15 (App Router) | **Vite 6 + React 19 + React Router 7** |
| Estilo | Tailwind + tokens | **CSS Modules co-localizados + `styles/tokens.css`** |
| Componentes | shadcn/ui | **Primitivos Radix embrulhados em `src/ui/`** |
| Tipografia | Inter + JetBrains Mono | **Geist + Geist Mono** |
| Ícones | Lucide | **SVG inline em `layout/icons.tsx`** |
| Testes | Vitest + Playwright | **Vitest co-localizado** (`*.test.ts` ao lado do código) |

**Estrutura de pastas**, copiada do padrão:

```
src/
├── styles/      tokens.css + global.css
├── api/         client.ts + types.ts
├── ui/          primitivos Radix: Select, Menu, Switch, Tooltip, Dialog, Combobox
├── components/  compartilhados do app: Button, Field, StatusBadge, Toast, format
├── layout/      AppLayout, NavGroup, navigation, useTheme, icons
├── providers/   a feature, com seus próprios componentes e CSS
├── auth/        LoginPage
└── pages/       uma por rota
```

**Decisões de aparência adotadas, e por que cada uma existe:**

1. **Sem barra superior.** O shell é um grid de duas colunas: lateral fixa de
   228px e conteúdo. Marca no topo da lateral, usuário e tema no rodapé dela.
   Devolve a altura inteira da tela ao conteúdo, que é o que escasseia numa
   tabela densa.
2. **Barra de sinal no item ativo** — barra vertical com o gradiente da marca,
   em vez de fundo chapado. Lê como posição, não como seleção.
3. **Profundidade por camadas, não por sombra:** canvas → painel → bloco →
   poço → controle. No tema escuro sombra some; borda não.
4. **Densidade de sala de controle:** texto de 13px, controles de 32px, linha
   de 40px.
5. **O fundo puxa para o azul, nunca cinza neutro.**

**Consequências.**

- Perdemos Server Components e o roteamento do Next. Não custa nada aqui: o
  Hub é uma aplicação atrás de login, sem página pública nem SEO.
- Ganhamos um build mais simples e um servidor de produção menor — nginx
  servindo estáticos, com `/api` encaminhado. O navegador chama **sempre**
  caminho relativo, então **não há CORS**: em desenvolvimento quem encaminha é
  o proxy do Vite; em produção, o nginx (e, acima dele, o Coolify).
- CSS Modules em vez de utilitários significa mais arquivos, e cada componente
  carrega o seu. Em troca, o CSS fica legível e ninguém precisa decorar
  abreviação.
- A regra que sobrevive de todas as ADRs anteriores: **a API é a única
  fronteira; nenhuma regra de domínio vive no frontend.**

---

<a id="adr-0028"></a>
## ADR-0028 — Agentes são criados por pipeline, a partir de linguagem natural

**Status:** aceita · **Decisor:** Juan Pablo (produto) · **Data:** 2026-12-02
**Base da decisão:** especificação entregue pelo dono do produto
(*Agent Creation Pipeline* v1.0), com a instrução *"esse vai ser o pipeline
para criar um agente"*.

**Decisão.** A criação de agentes passa a ser um pipeline de nove etapas que
transforma descrição em linguagem natural em agente publicado, com três
artefatos separados: **Blueprint** (o que construir), **Specification** (como
funciona) e **Runtime** (executa). Detalhado em
[pipeline de criação](../01-produto/pipeline-de-criacao.md).

**Relação com a [ADR-0012](#adr-0012).** Não a substitui: o wizard de quatro
passos vira a **visão avançada**, para quem quer mexer nos parâmetros
diretamente. A própria especificação prevê isso. As regras da 0012 continuam
valendo e agora são responsabilidade do pipeline: modelo primário obrigatório,
fallback validado por capacidade, publicar exige ter sido executado.

**Duas decisões minhas, dentro do que a especificação deixou em aberto:**

1. **A Specification é JSONB versionado, não colunas.** A especificação a
   descreve como documento JSON validável por schema e evoluível sem quebrar
   agentes existentes — isso exige JSON. Mantenho em coluna apenas o que
   precisa de chave estrangeira e índice (`model_id`, sobretudo): guardar o
   `model_id` dentro do JSON perderia a integridade referencial, e o catálogo
   de modelos é justamente o que não pode apontar para o vazio.
2. **O pipeline tem teto de custo próprio.** São 20 a 50 chamadas de LLM por
   agente criado, e o teto do agente não cobre o processo que o cria. Sem um
   teto separado, um loop de otimização vira uma conta que ninguém autorizou.
   As etapas usam um modelo barato por padrão, configurável.

**Consequências.** Construir o pipeline é construir um orquestrador com estado
persistido por etapa, retomada e eventos — não uma sequência de chamadas. Em
troca, uma falha na avaliação não obriga a repetir a análise de intenção, e
cada decisão fica auditável.

---

<a id="adr-0029"></a>
## ADR-0029 — Cada agente tem um chat próprio em `/a/{nome}`

**Status:** aceita · **Decisor:** Juan Pablo (produto) · **Data:** 2026-12-02
**Base da decisão:** instrução direta — *"para acessar um agente específico,
deve ser {host}/a/{agent_name}, e aí ele abre um chat, estilo ChatGPT"*.

**Decisão.** O `url_path` da [anatomia do agente](../01-produto/anatomia-do-agente.md)
ganha uma interface: `/a/{nome}` abre uma conversa com aquele agente, no
formato que todo mundo já conhece — histórico, resposta em streaming,
mensagem embaixo.

**O que isso define, e que não era óbvio:**

| Decisão | Razão |
|---|---|
| O chat é a **superfície de consumo**, separada do catálogo em `/agentes` | Quem usa um agente não quer ver configuração; quem o configura não quer rolar uma conversa |
| Conversa tem identidade própria e persiste | Sem isso, recarregar a página perde o contexto, e é o primeiro reflexo de quem está testando |
| O chat usa a **versão publicada**; o playground usa o rascunho | São públicos diferentes: um consome, o outro desenvolve |
| Cada resposta mostra custo e modelo usado, discretamente | É um Hub de IA: quem usa precisa poder notar que o agente caiu para um fallback |

**Consequências.** A conversa precisa de persistência (`conversations`,
`messages`), e o SSE do runtime passa a alimentar duas telas em vez de uma. O
caminho `/a/` fica fora de `/v1/`, como já previsto na anatomia: é superfície
de consumo, com autenticação e limite próprios.

---

<a id="adr-0030"></a>
## ADR-0030 — Escopo reduzido: só criação de agentes e os agentes

**Status:** aceita · **Decisor:** Juan Pablo (produto) · **Data:** 2026-12-02
**Base da decisão:** instrução direta — *"vamos implementar somente a lógica
de criação dos agentes e os agentes. Bases de conhecimento, workflow, fazemos
depois, vamos garantir que a criação de agentes está redondo"*.

**Decisão.** As fases F2 (conhecimento) e F4 (orquestração multiagente) saem
do caminho crítico. O foco é deixar a criação e a execução de agentes
completas antes de abrir frente nova.

**Concordo, e vale registrar por quê:** o pipeline de criação atravessa tudo —
intenção, modelo, ferramentas, validação, avaliação, publicação. Abrir
conhecimento e workflows antes dele estar redondo multiplicaria o que precisa
funcionar junto, e nenhuma das três coisas ficaria confiável.

**Consequências no pipeline**, que já as absorve por desenho:

- A etapa de descoberta reporta conhecimento como **dependência não
  atendida** — comportamento que a especificação já prevê para recurso
  inexistente, então nada precisa ser contornado.
- A etapa de arquitetura só produz `single_agent`.
- O catálogo mantém as telas de bases, ferramentas e workflows explicando o
  conceito e a fase, como hoje.

Quando as entidades existirem, as etapas passam a enxergá-las sem mudança de
desenho.

---

## ADR-0031 — Resposta do agente renderizada como Markdown, sem HTML bruto

**Status:** aceita · **Decisor:** Claude Opus · **Data:** 2026-12-02
**Base da decisão:** observação do comportamento real do agente publicado. Na
verificação do chat, a resposta do `planejador-de-viagens-corporativas` veio
com título (`#`), citação (`>`), **negrito**, lista e uma tabela de custos de
seis linhas. Renderizada como texto puro com `white-space: pre-wrap`, essa
tabela aparece como uma parede de pipes — a estrutura que o modelo produziu se
perde exatamente onde ela mais ajuda a ler.

**Decisão.** O chat renderiza a resposta do agente com `react-markdown` +
`remark-gfm` (tabelas, listas de tarefa, strikethrough). A mensagem do usuário
continua texto puro: o que a pessoa digitou deve aparecer como digitado, e não
reinterpretado.

**Por que não HTML bruto.** `react-markdown` não interpreta HTML embutido, e
essa é a propriedade que importa aqui: o texto vem de um modelo, e um modelo
pode ser induzido por conteúdo de terceiros — uma página que ele leu, um
documento de uma base futura — a escrever `<img onerror=…>`. Markdown dá
estrutura sem abrir essa porta. Nenhum `rehype-raw`, nenhum
`dangerouslySetInnerHTML`.

**Por que biblioteca e não parser próprio.** Tabela GFM com alinhamento,
lista aninhada e código cercado dão um parser de algumas centenas de linhas,
com um conjunto de casos de borda que já está resolvido e testado fora daqui.
Não é o lugar de gastar originalidade.

**Custo assumido.** Duas dependências novas no frontend
(`react-markdown`, `remark-gfm`), ~60 kB gzip. O componente é `memo`, porque
durante o streaming ele recebe um texto ligeiramente maior a cada token e
reparsear a árvore inteira por delta travaria respostas longas.

**Links do modelo** abrem em aba nova com `rel="noopener noreferrer nofollow"`:
o destino é escolhido pelo modelo, não pelo Hub.

---

## ADR-0032 — O chat ocupa a tela inteira, fora do layout do Hub

**Status:** aceita · **Decisor:** Claude Opus · **Data:** 2026-12-02
**Base da decisão:** ADR-0029 define `/a/{nome}` como *"o endereço que se
compartilha com quem só quer usar o agente"*. Quem recebe esse link não vai
operar o Hub — vai conversar. Um sidebar de catálogo e um cabeçalho de seção
acima da conversa roubariam largura e altura do histórico sem servir a essa
pessoa.

**Decisão.** `/a/:urlPath` é rota irmã de `/entrar`, não filha de `AppLayout`.
A página tem a própria barra lateral — a lista de conversas, como num chat
dedicado — e um cabeçalho com nome, descrição e modelo do agente.

**Ainda exige sessão.** O agente pertence a um workspace e o histórico é do
usuário; o endpoint já valida isso. Sem sessão, a página manda para o login —
o mesmo `session.onLost` que o `AppLayout` usa.

**Volta para o Hub.** Como não há sidebar, o símbolo da marca no canto do
cabeçalho leva ao catálogo. Sem ele, quem entra pelo link direto fica sem
saída visível.

---

## ADR-0033 — Ferramentas correlacionadas pelo id da chamada, não pelo nome

**Status:** aceita · **Decisor:** Claude Opus · **Data:** 2026-12-02
**Base da decisão:** o segundo turno da verificação do chat emitiu **cinco
`tool_started` de `calcular` antes de qualquer `tool_finished`** — o modelo
pediu `12 - 2`, `1200 + 320 + 80`, `600 * 2`, a subtração e a média, todos em
paralelo na mesma iteração.

**Decisão.** A interface casa `tool_started` com `tool_finished` pelo campo
`id` da chamada, que o runtime já emite (`toolu_…` da Anthropic). Casar por
nome colapsaria as cinco chamadas de `calcular` em uma, e o resultado de uma
apareceria como resultado de outra.

**O que isso evita de concreto:** a tela mostrando `calcular → 10` onde o
agente obteve `1600`. Um número errado atribuído a uma conta certa é pior que
nenhum número, porque parece verificado.

**Padrão do payload de evento.** Na mesma passagem, as leituras de campo do
SSE deixaram de usar `as` sobre o objeto inteiro e passaram por
`texto`/`numero`/`booleano`/`objeto`/`lista` em `api/sse.ts`, que conferem o
tipo. O motivo apareceu no mesmo teste: `cost_usd` chega como **string**
(`"0.011416"`), porque é `Decimal` no backend e `model_dump(mode="json")` o
serializa assim. `Number(d.cost_usd)` funcionava por acidente; a leitura
tipada funciona por desenho, e um `NaN` vira `null` em vez de atravessar a
tela.
