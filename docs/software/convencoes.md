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

Vite + React + React Router + CSS Modules + Radix, no padrão do Lognix
([ADR-0027](../planning/05-decisoes/adr.md#adr-0027)).

**Estrutura.** Primitivo em `ui/`, compartilhado do app em `components/`,
moldura em `layout/`, e **uma pasta por feature** com seus próprios
componentes, CSS e testes:

```
src/
├── styles/      tokens.css + global.css
├── api/         client.ts + types.ts
├── ui/          Radix embrulhado: Select, Menu, Switch, Tooltip, Dialog, Combobox
├── components/  Button, Field, StatusBadge, Toast, EmptyState, format
├── layout/      AppLayout, NavGroup, navigation, useTheme, icons
├── providers/   a feature inteira, inclusive chain.ts e chain.test.ts
├── auth/        LoginPage
└── pages/       uma por rota
```

**CSS Modules co-localizados.** Cada componente leva o seu `*.module.css` ao
lado. Nada de classe utilitária: o CSS fica legível e ninguém precisa decorar
abreviação.

**Cor.** Nenhum componente usa cor literal — só token de
[`tokens.css`](../../web/src/styles/tokens.css). Cor é informação: status e
ação primária, nada mais.

**Status.** Sempre pelo `StatusBadge`, fonte única dos estados visuais, e
nunca comunicado só por cor — o rótulo textual sempre acompanha.

**Regra testável sai do componente.** A lógica da cadeia de fallback vive em
`providers/chain.ts`, com teste ao lado. Regra dentro de JSX não é testável, e
o que não é testado diverge.

**Toda mutação dá retorno.** `useToast` em cada `onSuccess` e `onError`. Ação
que muda estado sem confirmar visível deixa a pessoa clicando duas vezes.

**Controle desabilitado explica o motivo.** Tooltip com a razão, sempre. É o
que mais gera chamado quando falta.

**Erros.** `ApiError` carrega o Problem Details inteiro, com `fieldError()`
para ligar a validação ao campo; `ErrorState` mostra `title`, `detail` e
`type`. Nunca "algo deu errado".

**Estados de lista.** Carregando (skeleton com a geometria final), vazio
(explicando o conceito e oferecendo o próximo passo) e erro são variantes do
próprio componente, não telas separadas.

**Caminho relativo sempre.** O cliente chama `/api/...`; quem resolve o
destino é o proxy (Vite em desenvolvimento, nginx em produção). Não há URL de
API no navegador, e portanto não há CORS.

**Regra de fronteira.** Nenhuma regra de domínio no frontend. A API é a única
fronteira — cláusula que sobreviveu a todas as trocas de stack.

## Git

Mensagem de commit em português, imperativo no título, corpo explicando **por
quê**. Mudança que contraria um documento de `planning/` exige atualizar o
documento ou registrar uma ADR nova no mesmo commit.
