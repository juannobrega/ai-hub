# Planejamento

Especificações de **o que** o AI Hub é e **como** será construído, antes de existir
código. Enquanto a implementação não começar, esta é a única pasta que muda.

```
planning/
├── 01-produto/        o que o Hub faz e como se apresenta
├── 02-arquitetura/    como é construído por dentro
├── 03-governanca/     segurança, acesso, dados
├── 04-roadmap/        em que ordem construir
└── 05-decisoes/       por que foi decidido assim (ADRs)
```

## 01 — Produto

| Doc | Leia para |
|---|---|
| [Visão geral](01-produto/visao-geral.md) | Entender o problema, objetivos, personas, escopo e glossário |
| [Pipeline de criação](01-produto/pipeline-de-criacao.md) | Como uma descrição em linguagem natural vira um agente publicado: as nove etapas, os três artefatos e as regras inegociáveis |
| [Anatomia do agente](01-produto/anatomia-do-agente.md) | As quatro camadas de um agente: caminho de URL, componentes compartilhados, memória própria e models |
| [Funcionalidades](01-produto/funcionalidades.md) | Ver o catálogo completo de features, com prioridade e fase |
| [Frontend e UX](01-produto/frontend-ux.md) | Projetar as telas: shell, catálogo, páginas de entidade, playground, traces, **wizard de criação de agente**, **configurações** |
| [Design system](01-produto/design-system.md) | Tokens de cor, tipografia, densidade, componentes, acessibilidade, atalhos |

## 02 — Arquitetura

| Doc | Leia para |
|---|---|
| [Arquitetura](02-arquitetura/arquitetura.md) | Componentes, stack, estrutura de pastas, fluxos, deployment |
| [Modelo de dados](02-arquitetura/modelo-de-dados.md) | Entidades, DDL do Postgres, schema do Weaviate, retenção |
| [API](02-arquitetura/api.md) | Contratos REST, streaming SSE, erros, webhooks, limites |
| [Provedores de LLM](02-arquitetura/provedores-llm.md) | Abstração multi-provider, adapters, fallback, custo |
| [Orquestração multiagente](02-arquitetura/orquestracao-multiagente.md) | Padrões de workflow, motor de execução, barramento A2A, handoff |
| [Rotinas e triggers](02-arquitetura/rotinas-e-triggers.md) | Cron, webhook, eventos, retry, concorrência, filas |

## 03 — Governança

| Doc | Leia para |
|---|---|
| [Segurança e governança](03-governanca/seguranca-governanca.md) | Ameaças, auth, RBAC, segredos, guardrails, budgets, auditoria, retenção |

## 04 — Roadmap

| Doc | Leia para |
|---|---|
| [Fases de implementação](04-roadmap/fases-implementacao.md) | As 9 fases (F0–F8), entregáveis, critérios de aceite, riscos |

## 05 — Decisões

| Doc | Leia para |
|---|---|
| [ADRs](05-decisoes/adr.md) | As 24 decisões tomadas — com **quem decidiu** e **com base em quê** |
| [Decisões pendentes](05-decisoes/decisoes-pendentes.md) | O que ainda depende do dono do produto — **4 dos 14 já respondidos** |

---

## Trilhas de leitura

| Se você é… | Leia nesta ordem |
|---|---|
| **Patrocinador / PM** | Visão geral → Funcionalidades → Fases |
| **Designer** | Visão geral → Design system → Frontend e UX |
| **Dev backend** | Arquitetura → Modelo de dados → API → ADRs → Fases |
| **Dev frontend** | Design system → Frontend e UX → API → ADR-0013/0014/0019 |
| **Infra / SRE** | Arquitetura (§2.6) → Segurança e governança → Fases (F8) |
| **Segurança** | Segurança e governança → Modelo de dados (§3.11) → ADR-0007 |

## Convenções destes documentos

- **Prioridades:** `P0` = MVP, `P1` = primeira versão completa, `P2` = evolução.
- **Fases:** `F0`–`F8`, definidas em [fases de implementação](04-roadmap/fases-implementacao.md).
- Blocos SQL e JSON são **esboços de contrato**, não migrações finais — valem como
  intenção de modelagem.
- Decisão com impacto estrutural vira ADR; sem ADR, é detalhe de implementação.
- **Toda decisão registra decisor e base** — `Juan Pablo (produto)` ou
  `Claude Opus 5`. O que ainda não pode ser decidido está em
  [decisões pendentes](05-decisoes/decisoes-pendentes.md), nunca escondido como
  suposição dentro de um doc.
