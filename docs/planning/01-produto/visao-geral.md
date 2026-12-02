# 01 — Visão geral

## 1.1 Problema

Iniciativas de IA dentro de uma organização costumam nascer dispersas: cada time cria
seu próprio script, com sua própria chave de API, seu próprio jeito de fazer RAG e
nenhum registro de custo, qualidade ou propriedade. O resultado é duplicação de
esforço, risco de vazamento de dados e impossibilidade de responder perguntas básicas
como *"quais agentes existem?"*, *"quem é o dono deste agente?"*, *"quanto gastamos em
tokens no mês?"* ou *"este agente tem acesso a qual base?"*.

## 1.2 Proposta

Um **Hub de IA**: uma plataforma única onde agentes, bases de conhecimento,
ferramentas, workflows e rotinas são **entidades de primeira classe**, registradas em
um catálogo, com dono, ciclo de vida, versionamento, histórico de execução e custo
atribuído.

O modelo mental vem do Backstage: *tudo é uma entidade no catálogo; toda entidade tem
uma página padronizada; toda página tem as mesmas abas.*

## 1.3 Objetivos

1. **Criar agentes sem escrever código** — definição declarativa (prompt, modelo,
   parâmetros, ferramentas, bases, guardrails), versionada e publicável.
2. **Conectar agentes a conhecimento** — ingestão de fontes heterogêneas, chunking,
   embedding, busca híbrida e **citações rastreáveis** na resposta.
3. **Fazer agentes colaborarem** — orquestração multiagente com padrões
   explícitos (pipeline, supervisor, grupo) e um barramento de mensagens auditável.
4. **Automatizar** — rotinas disparadas por cron, webhook ou evento, com retry,
   timeout e histórico de execuções.
5. **Governar** — propriedade por time, RBAC, secrets fora do banco, orçamento por
   escopo, trilha de auditoria e aprovação humana onde necessário.
6. **Observar** — traces por execução (chamada de LLM, ferramenta, retrieval), custo
   por token, latência e avaliação de qualidade.

## 1.4 Não-objetivos (nesta primeira geração)

- Treinar ou fazer fine-tuning de modelos.
- Servir modelos próprios (inferência local em GPU).
- Ser um produto SaaS multi-organização. Multi-tenancy existe como **workspace**
  interno, não como isolamento de clientes externos.
- Substituir o data warehouse ou a plataforma de dados existente.

## 1.5 Personas

| Persona | Quem é | O que precisa |
|---|---|---|
| **Construtor de agentes** | Analista técnico, PM técnico, dev | Criar e iterar agentes pela UI, testar no playground, publicar versões |
| **Engenheiro de plataforma** | Dev backend/infra | Registrar ferramentas, conectar MCP servers, integrar via API, operar o Hub |
| **Dono de domínio** | Líder de área | Ver agentes do seu time, aprovar publicações, acompanhar custo |
| **Consumidor** | Qualquer colaborador | Usar um agente publicado via chat ou via API |
| **Segurança / Compliance** | Infosec | Auditar acessos, guardrails, retenção e vazamento de dados |

## 1.6 Escopo funcional (resumo)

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

Detalhamento em [Funcionalidades](funcionalidades.md).

## 1.7 Glossário

| Termo | Definição |
|---|---|
| **Agent** | Entidade configurada com prompt, modelo, ferramentas e bases; executável |
| **Agent Version** | Snapshot **imutável** da configuração de um agente |
| **Knowledge Base (KB)** | Coleção de documentos indexada para busca semântica |
| **Source** | Origem de documentos de uma KB (upload, URL, Git, S3, SQL...) |
| **Chunk** | Fragmento de documento, unidade de indexação e de citação |
| **Tool** | Capacidade invocável por um agente (HTTP, MCP, função, outro agente) |
| **Workflow** | Composição de agentes/steps com topologia definida |
| **Routine** | Workflow ou agente + trigger (cron/webhook/evento) + política de retry |
| **Run** | Uma execução concreta de agente, workflow, rotina, ingestão ou eval |
| **Span** | Unidade dentro de um Run (uma chamada de LLM, uma tool, um retrieval) |
| **Provider** | Fornecedor de inferência (Anthropic, OpenRouter, ...) |
| **Guardrail** | Verificação de entrada/saída (PII, moderação, schema, tópicos) |
| **A2A** | *Agent-to-agent* — troca de mensagens estruturadas entre agentes |
