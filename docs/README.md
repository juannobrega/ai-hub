# AI Hub — Documentação

> **Status:** planejamento (pré-implementação) · **Atualizado:** 2026-12-01

Plataforma interna para **criar, conectar, orquestrar e operar agentes de IA**:
um *developer portal* para IA, inspirado no [Backstage](https://backstage.io) —
catálogo de entidades, páginas de entidade padronizadas, propriedade por time e ciclo
de vida explícito.

```
docs/
├── planning/   especificações: o que construir e por quê
└── software/   documentação do que existe  →  setup-local.md
```

Primeiro código no repositório: [`docker-compose.yml`](../docker-compose.yml)
(Postgres + Weaviate + Redis), escrito e **validado em execução** em 2026-12-01 —
ver [setup-local](software/setup-local.md).

## Comece aqui

→ **[planning/](planning/)** — índice completo com trilhas de leitura por papel
(PM, designer, backend, frontend, infra, segurança).

Atalhos:

| Para | Documento |
|---|---|
| Entender o produto | [Visão geral](planning/01-produto/visao-geral.md) |
| Ver todas as features | [Funcionalidades](planning/01-produto/funcionalidades.md) |
| Desenhar as telas | [Frontend e UX](planning/01-produto/frontend-ux.md) · [Design system](planning/01-produto/design-system.md) |
| Entender o sistema | [Arquitetura](planning/02-arquitetura/arquitetura.md) |
| Saber a ordem de construção | [Fases de implementação](planning/04-roadmap/fases-implementacao.md) |
| Entender o "por quê" das escolhas | [ADRs](planning/05-decisoes/adr.md) |
| **Saber o que falta decidir** | [Decisões pendentes](planning/05-decisoes/decisoes-pendentes.md) |

## Decisões já fechadas

| Tema | Decisão |
|---|---|
| Backend | **Python** (FastAPI) — ecossistema de IA maduro |
| Provedores de LLM | **Multi-provider desde o dia 1**; começamos com **Anthropic** e **OpenRouter** |
| Banco relacional | **PostgreSQL** (fonte de verdade) |
| Vector store | **Weaviate** (índice derivado, sempre reconstruível) |
| Criação de agente | Modelo primário **obrigatório** + fallbacks opcionais ordenados + configuração explícita, em wizard de 4 passos |
| Provedores | Configurados **uma vez** em `Configurações → Provedores`, globais para todo o workspace |
| Frontend | **Next.js + TypeScript + Tailwind + shadcn/ui**, com design system próprio — decidido por Claude Opus 5 em 2026-12-01 |
| Embeddings | **BGE-M3 local** (`fastembed`) — nenhum provedor em uso oferece embeddings |
| Deploy | **Servidor próprio via Coolify** — o `docker-compose.yml` é o artefato de implantação |

## Escopo em uma tela

```
┌─────────────────────────────────────────────────────────────┐
│                        AI HUB                               │
├──────────────┬──────────────┬───────────────┬───────────────┤
│  Catálogo    │  Agentes     │ Conhecimento  │  Ferramentas  │
│  entidades,  │  definição,  │  fontes,      │  HTTP/OpenAPI │
│  owners,     │  versões,    │  ingestão,    │  MCP, Python, │
│  ciclo de    │  playground  │  RAG, busca   │  agent-as-tool│
│  vida, grafo │              │  híbrida      │               │
├──────────────┼──────────────┼───────────────┼───────────────┤
│ Orquestração │  Rotinas     │ Observabili-  │  Governança   │
│  pipeline,   │  cron,       │  dade         │  RBAC, secrets│
│  supervisor, │  webhook,    │  traces,      │  budgets,     │
│  grupo, A2A  │  eventos     │  custos,evals │  auditoria    │
└──────────────┴──────────────┴───────────────┴───────────────┘
```

**Marco MVP:** fases F0–F2 — criar um agente com RAG, testar no playground e consumir
por API, com trace e custo. Multiagente e rotinas vêm depois (F4, F5).
