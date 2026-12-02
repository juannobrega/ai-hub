# Convenções de código

## Backend (Python)

**Estrutura.** `apps/api/src/ai_hub/` com camadas que só dependem para dentro:

```
api/          routers, dependências, erros HTTP   → depende de domain, db
domain/       regras e tipos puros                → não depende de nada
db/           modelos, sessão, migrações          → depende de domain
clients/      Redis, Weaviate                     → depende de config
security/     senhas, chaves, sessões             → depende de config
worker/       jobs                                → depende de tudo acima
scheduler/    laço de agendamento                 → depende de tudo acima
```

Regra prática: `domain/` não importa FastAPI nem SQLAlchemy. Se uma regra
precisar de request ou de sessão para existir, ela não pertence a `domain/`.

**Tipagem.** `mypy --strict` passa. `# type: ignore` sempre com o código do erro
entre colchetes **e** um comentário dizendo por quê.

**Async.** Nada de I/O bloqueante no event loop. Parsing pesado (PDF) vai para
`run_in_executor`.

**Erros.** Erro de domínio levanta `ProblemError` (ou um dos atalhos de
`api/errors.py`). O `type` é identificador estável — integrações dependem dele;
o `detail` é texto pt-BR e pode mudar ([ADR-0020](../planning/05-decisoes/adr.md#adr-0020)).

**JSONB.** Todo campo JSONB tem um modelo Pydantic correspondente. O JSONB não
é desculpa para dado sem contrato — ver `WorkspaceSettingsStored`.

**Segredos.** Nunca em log, span ou payload de run. Valores vêm de `Settings`
como `SecretStr` e o acesso é explícito (`.get_secret_value()`), o que torna o
vazamento acidental visível na revisão.

**Ferramentas.** `ruff` (lint + format, linha 100, `BLE` habilitado),
`mypy --strict`, `pytest`. `make lint` e `make test`.

**Except amplo.** `except Exception` é permitido apenas onde a função é uma
sonda ou um normalizador — e sempre com `# noqa: BLE001` seguido do motivo. A
regra `BLE` está ligada justamente para que a exceção seja deliberada.

**Testes de provedor.** Nunca chamam a rede. Os adapters aceitam `http_client`
no construtor e os testes injetam `httpx2.MockTransport` — ver a armadilha do
`httpx2` em [provedores de LLM §6](../planning/02-arquitetura/provedores-llm.md).
Adicionar um provedor é acrescentar um caso em `tests/providers/conftest.py`;
a suíte de contrato roda os mesmos testes contra todos.

## Frontend (TypeScript)

**Estrutura.**

```
app/           rotas (App Router)
components/
  shell/       AppShell, Sidebar, Topbar, PageHeader
  ui/          design system: Button, StatusBadge, EmptyState, …
lib/           cliente de API, tipos, tokens de entidade
messages/      strings pt-BR
```

**Cor.** Nenhum componente usa cor literal — só token de
[`globals.css`](../../web/app/globals.css). Cor é informação: status e ação
primária, nada mais ([design system](../planning/01-produto/design-system.md)).

**Status.** Sempre pelo `StatusBadge`, que é a fonte única dos seis estados
visuais. Nenhuma tela inventa o sétimo, e status nunca é comunicado só por cor.

**Ícones.** Sempre de `lib/entities.ts`. A mesma entidade usa o mesmo ícone em
navegação, tabela, header, grafo e busca.

**Erros.** `ApiError` carrega o Problem Details inteiro; `ErrorState` mostra
`title`, `detail` e `type`. Nunca "algo deu errado".

**Estados de lista.** Carregando (skeleton com a geometria final), vazio
(explicando o conceito e oferecendo o próximo passo) e erro são variantes do
próprio componente, não telas separadas.

**Regra de fronteira.** Nenhuma regra de domínio no frontend. A API é a única
fronteira — cláusula sobrevivente da ADR-0010.

## Git

Mensagem de commit em português, imperativo no título, corpo explicando **por
quê**. Mudança que contraria um documento de `planning/` exige atualizar o
documento ou registrar uma ADR nova no mesmo commit.
