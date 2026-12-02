# Anatomia de um agente

> **Decisor:** Juan Pablo (produto) · **Data:** 2026-12-02
> **Base da decisão:** diagrama fornecido pelo dono do produto, com a instrução
> *"quero que sigam essa anatomia"*. Este documento é a leitura normativa dele;
> o modelo de dados e a API derivam daqui, não o contrário.

```
┌─ AGENTE ──────────────────────────────────────────────────────────┐
│                                                                    │
│  ┌──────────────────────────────────────────────────────────────┐ │
│  │                         url path                             │ │
│  └──────────────────────────────────────────────────────────────┘ │
│                                                                    │
│  ┌── AI HUB · componentes compartilhados ──┐ ┌── do agente ─────┐ │
│  │                                          │ │                  │ │
│  │   ┌──────────────────────────────────┐   │ │  ┌────────────┐  │ │
│  │   │             Tools                │   │ │  │            │  │ │
│  │   └──────────────────────────────────┘   │ │  │  Memória   │  │ │
│  │   ┌──────────────────────────────────┐   │ │  │  própria   │  │ │
│  │   │            Memória               │   │ │  │            │  │ │
│  │   └──────────────────────────────────┘   │ │  └────────────┘  │ │
│  └──────────────────────────────────────────┘ └──────────────────┘ │
│                                                                    │
│  ┌──────────────────────────────────────────────────────────────┐ │
│  │                          Models                              │ │
│  └──────────────────────────────────────────────────────────────┘ │
└────────────────────────────────────────────────────────────────────┘
```

Quatro camadas, de cima para baixo.

---

## 1. `url path` — o agente é endereçável

Cada agente tem um **caminho de URL próprio**, estável, que é como o mundo
fora do Hub fala com ele:

```
POST  /a/{url_path}            invocar (JSON ou SSE)
GET   /a/{url_path}            metadados públicos do agente
POST  /a/{url_path}/chat/completions    fachada compatível com OpenAI
```

Decisões que isto implica:

| Decisão | Razão |
|---|---|
| `url_path` é campo próprio, **separado do `slug`** | O slug organiza o catálogo e pode ser renomeado com o tempo; o caminho é contrato publicado — quem integrou não pode quebrar porque alguém achou um nome melhor |
| Único por workspace, imutável após a primeira publicação | Caminho que muda é integração que quebra em silêncio |
| Namespace `/a/` separado de `/v1/` | O que está sob `/a/` é superfície de consumo, com rate limit e autenticação próprios; `/v1/` é a API de gestão |
| Versão da definição **não** entra no caminho | Quem consome quer "o agente de suporte", não "a v7". Fixar versão é parâmetro opcional, não caminho diferente |

## 2. Componentes compartilhados do Hub

O que vive no catálogo e é **reaproveitado por vários agentes**. É a razão de
existir um Hub em vez de scripts soltos: uma ferramenta escrita uma vez serve
a todos, com uma credencial, uma política de aprovação e um lugar para auditar.

### Tools

Já modeladas ([modelo de dados §3.7](../02-arquitetura/modelo-de-dados.md)).
Entram em F3. O agente **vincula** ferramentas; não as define.

### Memória compartilhada

Memória registrada no Hub e vinculável a vários agentes. Serve ao caso em que
dois agentes precisam enxergar o mesmo estado — o supervisor e o especialista
conversando sobre o mesmo cliente, por exemplo, sem copiar contexto entre eles
([ADR-0008](../05-decisoes/adr.md#adr-0008)).

Vínculo com modo explícito: um agente pode **ler** uma memória compartilhada
sem poder escrever nela. Sem isso, memória compartilhada vira canal de
contaminação entre agentes que não deveriam se influenciar.

## 3. Componente específico do agente

A **memória própria**, que nasce e morre com o agente e não é visível a mais
ninguém. É o default: um agente começa com memória privada e só ganha acesso a
memória compartilhada quando alguém decide vinculá-la.

> **Por que a distinção importa.** Memória é onde o dado sensível se acumula
> sem que ninguém tenha decidido isso. Separar escopo no modelo — em vez de
> tratar tudo como "contexto" — é o que permite responder "quem mais enxerga
> esta conversa?" sem ler código.

### Tipos de memória previstos

| Tipo | O que guarda | Escopo típico |
|---|---|---|
| `conversation` | Janela de mensagens recentes, com sumarização ao estourar | agente |
| `summary` | Resumo progressivo da conversa | agente |
| `key_value` | Fatos estruturados (`cliente_id`, preferências) | agente ou compartilhada |
| `vector` | Episódios passados recuperáveis por similaridade | compartilhada |

A base de conhecimento (RAG) **não** é memória: é fonte de leitura, curada e
versionada fora do agente. Memória é o que o agente acumula em uso.

## 4. Models

A camada que atravessa todo o agente: o modelo primário e a **cadeia de
fallback** entre modelos e provedores — já implementada
([execução em cadeia](../02-arquitetura/provedores-llm.md)). No diagrama ela
aparece na base porque sustenta tudo que está acima: sem modelo disponível, nem
ferramenta nem memória produzem resposta.

A relação com a cadeia global:

- o agente escolhe seu **primário** (obrigatório, [ADR-0012](../05-decisoes/adr.md#adr-0012));
- a cadeia configurada nos provedores é a **rede de segurança** a partir dali;
- o agente pode declarar fallbacks próprios, que têm precedência sobre a global.

---

## Consequências no modelo de dados

Entra em F1, junto com os agentes:

```sql
-- A anatomia, traduzida

ALTER TABLE agents ADD COLUMN url_path text NOT NULL;   -- camada 1
ALTER TABLE agents ADD CONSTRAINT uq_agents_url_path UNIQUE (workspace_id, url_path);

CREATE TABLE memories (                                  -- camadas 2 e 3
  id            uuid PRIMARY KEY,
  workspace_id  uuid NOT NULL REFERENCES workspaces(id),
  slug          text NOT NULL,
  name          text NOT NULL,
  scope         text NOT NULL,     -- shared | agent
  owner_agent_id uuid REFERENCES agents(id) ON DELETE CASCADE,
  kind          text NOT NULL,     -- conversation | summary | key_value | vector
  config        jsonb NOT NULL DEFAULT '{}',
  retention     jsonb NOT NULL DEFAULT '{}',
  UNIQUE (workspace_id, slug),
  -- Memória de agente tem dono; compartilhada não tem. O banco garante.
  CHECK ((scope = 'agent') = (owner_agent_id IS NOT NULL))
);

-- agent_versions ganha o vínculo, com modo explícito:
--   memory_bindings: [{memory_id, mode: "read" | "read_write"}]
--   tool_bindings:   [{tool_id, alias, approval}]     (já previsto)
--   model_id + fallback_model_ids                      (já previsto)
```

A página de entidade do agente passa a ter uma aba **Memória**, mostrando as
duas colunas do diagrama: o que é compartilhado (e com quem) e o que é
próprio.
