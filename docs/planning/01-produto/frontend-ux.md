# Frontend e UX

> **Status:** especificação funcional. Define **estrutura, telas, estados e
> comportamento**.
> **Stack:** Vite + React + React Router + CSS Modules + Radix, no padrão do
> Lognix ([ADR-0027](../05-decisoes/adr.md#adr-0027)).
> **Design visual:** os valores vivem em
> [`web/src/styles/tokens.css`](../../../web/src/styles/tokens.css); os
> princípios, em [Design system](design-system.md).
>
> **Atenção:** os wireframes abaixo foram desenhados antes da ADR-0027 e mostram
> uma barra superior que **não existe** mais — a marca ficou no topo da lateral e
> o usuário no rodapé dela. A organização das telas e o conteúdo de cada uma
> seguem valendo; a moldura, não.

## 1. Modelo mental: portal, não dashboard

Herança direta do Backstage:

1. **Shell constante** — barra superior + navegação lateral sempre presentes.
2. **Catálogo como entrada** — listas filtráveis de entidades, não telas ad-hoc.
3. **Página de entidade padronizada** — header idêntico + abas; quem aprendeu a página
   de um Agente sabe navegar a de uma KB.
4. **Densidade de informação** — tabelas e listas antes de cards grandes; o usuário é
   técnico e quer ver muita coisa de uma vez.
5. **Sóbrio por padrão** — cor é reservada para **status** e para a ação primária.

## 2. Shell

```
┌──────────────────────────────────────────────────────────────────────────────┐
│ ◧ AI Hub   [⌘K buscar agentes, bases, ferramentas…]   ⟳ runs 3  ⚠ 1  👤 Juan │
├────────────────┬─────────────────────────────────────────────────────────────┤
│                │                                                             │
│ ⌂ Início       │                                                             │
│                │                      CONTEÚDO                               │
│ CATÁLOGO       │                                                             │
│  ◆ Agentes     │                                                             │
│  ▤ Bases       │                                                             │
│  ⚒ Ferramentas │                                                             │
│  ⇄ Workflows   │                                                             │
│  ⏱ Rotinas     │                                                             │
│                │                                                             │
│ OPERAÇÃO       │                                                             │
│  ▶ Playground  │                                                             │
│  ≡ Execuções   │                                                             │
│  ✓ Aprovações 1│                                                             │
│  ◔ Métricas    │                                                             │
│  ✎ Avaliações  │                                                             │
│                │                                                             │
│ ADMIN          │                                                             │
│  ⚙ Provedores  │                                                             │
│  🔑 Credenciais│                                                             │
│  ◫ Times       │                                                             │
│  $ Orçamentos  │                                                             │
│  ⧉ Auditoria   │                                                             │
└────────────────┴─────────────────────────────────────────────────────────────┘
```

- **Barra superior:** busca global (⌘K / Ctrl+K), indicador de runs ativos (clicável →
  Execuções filtradas por `running`), badge de alertas, seletor de workspace, usuário.
- **Lateral:** colapsável, agrupada em CATÁLOGO / OPERAÇÃO / ADMIN. Seção ADMIN só
  aparece para papéis `platform`/`admin`.
- **Breadcrumb** no topo do conteúdo: `Agentes / suporte-n1 / Versões / v7`.
- Tema claro e escuro.

### Paleta de status

Definida uma única vez em [Design system §2.3](design-system.md) — seis estados
visuais (neutro, sucesso, em progresso, atenção, erro, inativo), cada um com cor
**e** ícone **e** rótulo. Nenhuma tela inventa um sétimo.

## 3. Padrão de página de catálogo

```
┌──────────────────────────────────────────────────────────────────────────────┐
│ Agentes                                                   [+ Novo agente]   │
│ ┌──────────┐ ┌─────────┐ ┌──────────┐ ┌───────┐ ┌──────────┐  ⊞ grade/lista │
│ │ Buscar…  │ │ Dono ▾  │ │ Status ▾ │ │ Tag ▾ │ │ Modelo ▾ │                │
│ └──────────┘ └─────────┘ └──────────┘ └───────┘ └──────────┘                │
├──────────────────────────────────────────────────────────────────────────────┤
│ NOME               DONO         STATUS      MODELO        BASES  RUNS 7d  $  │
│ ◆ suporte-n1       ◫ Suporte    ● published opus-5         2      1.240  12,30│
│   Atende dúvidas de clientes nível 1                                         │
│ ◆ analista-fiscal  ◫ Financeiro ● published sonnet-5       5        312  41,80│
│ ◆ redator-final    ◫ Marketing  ○ draft     haiku-4.5       0          8  0,04│
│ ◆ classificador    ◫ Plataforma ⊘ deprecat. sonnet-5        0          0  0,00│
├──────────────────────────────────────────────────────────────────────────────┤
│                                              ‹ anterior   1-20 de 47   › │
└──────────────────────────────────────────────────────────────────────────────┘
```

Válido para Agentes, Bases, Ferramentas, Workflows e Rotinas — mudam apenas as colunas:

| Entidade | Colunas específicas |
|---|---|
| Agentes | Modelo, Bases, Ferramentas, Runs 7d, Custo 7d |
| Bases | Docs, Chunks, Modelo de embedding, Última indexação, Tamanho |
| Ferramentas | Tipo, Efeito (read/write/destructive), Aprovação, Agentes que usam |
| Workflows | Tipo (pipeline/supervisor/grafo), Nós, Runs 7d, Taxa de sucesso |
| Rotinas | Trigger, Próxima execução, Última execução, Sucesso 30d, Custo 30d |

Estados obrigatórios em toda lista: **carregando** (skeleton), **vazio** (com CTA e
link para o template), **erro** (com retry), **filtro sem resultado** (com "limpar
filtros").

## 4. Padrão de página de entidade

```
┌──────────────────────────────────────────────────────────────────────────────┐
│ ‹ Agentes                                                                    │
│ ◆ suporte-n1                               ● published v7                    │
│ Atende dúvidas de clientes nível 1                                           │
│ ◫ Suporte · 🏷 cx, pt-br · atualizado há 2 dias por Ana                      │
│                            [▶ Abrir no Playground] [Editar] [⋯]              │
├──────────────────────────────────────────────────────────────────────────────┤
│ Visão geral │ Configuração │ Versões │ Execuções │ Dependências │ Permissões  │
└──────────────────────────────────────────────────────────────────────────────┘
```

Header sempre com: ícone+nome, slug, status, descrição, dono, tags, última alteração,
ação primária e menu `⋯` (clonar, exportar YAML, arquivar).

### 4.1 Agente — abas

**Visão geral**
- KPIs 7d: runs, taxa de sucesso, p95 de latência, custo, tokens.
- Cartões de vínculo: Modelo (+fallbacks), Bases de conhecimento, Ferramentas.
- Sparkline de runs/dia e custo/dia.
- Últimos 5 runs (status, duração, custo, link para o trace).
- Avisos: "sem dataset de avaliação", "sem guardrails", "sem dono" → nudges de
  maturidade.

**Configuração** (editor da versão em rascunho)
```
┌─────────────────────────────────────────┬──────────────────────────────┐
│ Prompt de sistema                       │ Modelo                       │
│ ┌─────────────────────────────────────┐ │  [anthropic / opus-5     ▾]  │
│ │ Você é um atendente de nível 1…     │ │  Fallback: [sonnet-5     ▾]  │
│ │ {{#if cliente}}Cliente: {{cliente}} │ │  Temperatura  [0.2]──────○── │
│ │ {{/if}}                             │ │  Máx. tokens  [2048]         │
│ └─────────────────────────────────────┘ │                              │
│ ⓘ 412 tokens · variáveis: cliente, hoje │ Bases de conhecimento        │
│                                         │  ▤ politicas-rh   top-k 8 ⚙  │
│ Saída estruturada        [ JSON Schema ]│  ▤ faq-produto    top-k 4 ⚙  │
│ Guardrails   ☑ PII  ☑ tópicos  ☐ judge  │  [+ vincular base]           │
│ Limites  iter 8 · 60s · US$ 0,50        │                              │
│                                         │ Ferramentas                  │
│                                         │  ⚒ abrir_ticket   👤 aprov. ⚙│
│                                         │  ⚒ buscar_pedido  ⚡ auto   ⚙│
│                                         │  [+ vincular ferramenta]     │
├─────────────────────────────────────────┴──────────────────────────────┤
│ Alterações não salvas      [Descartar] [Salvar rascunho] [Publicar v8] │
└────────────────────────────────────────────────────────────────────────┘
```
Regra de UX central: **publicar é um ato explícito**. Editar cria/atualiza rascunho;
nada afeta produção até o Publicar, que mostra um diff antes de confirmar.

**Versões** — timeline (v7 publicada, v6, v5…) com autor, changelog, diff lado a lado
entre duas versões e ações *Reverter* / *Comparar no Playground*.

**Execuções** — lista filtrável de runs do agente (mesmo componente da tela global).

**Dependências** — grafo: bases consumidas, ferramentas usadas, workflows e rotinas que
chamam este agente, agentes que o usam como ferramenta. Clique navega.

**Permissões** — quem pode ver/editar/invocar; visibilidade; API keys com acesso.

### 4.2 Base de conhecimento — abas

**Visão geral** — status de indexação, contagens, modelo de embedding, política de
chunking, tamanho, última sincronização, agentes que a consomem.

**Fontes**
```
TIPO    NOME                   ITENS  ÚLTIMO SYNC    AGENDA      STATUS
🌐 url  intranet.rh/politicas    142   há 2 h         0 3 * * *   ● ok
📁 up   manuais-2026.zip          38   há 3 dias      —           ● ok
⎇ git   docs-produto@main        510   há 1 h         0 * * * *   ⚠ 3 falhas
                                                        [+ Adicionar fonte]
```
Fonte com falha expande e lista os documentos que falharam, com a mensagem de erro.

**Documentos** — tabela com busca, status por documento, tamanho, chunks, link para a
origem; drawer abre os chunks do documento com `heading_path` e contagem de tokens.

**Testar busca** — tela de depuração de retrieval:
```
┌──────────────────────────────────────────────────────────────────────┐
│ Consulta: [prazo de reembolso                          ]  [Buscar]  │
│ top-k [5]   α vetor↔BM25 ──────●────── 0.5   ☑ rerank   filtros ▾   │
├──────────────────────────────────────────────────────────────────────┤
│ 1. 0.91  Política de Viagens v4 › Reembolso › Prazos                 │
│    "O reembolso deve ser solicitado em até 30 dias…"                 │
│    vetor 0.88 · bm25 6.2 · rerank 0.95            [ver documento]    │
│ 2. 0.84  …                                                           │
└──────────────────────────────────────────────────────────────────────┘
```
Essa tela existe porque a pergunta "por que o agente não achou isso?" precisa de
resposta sem abrir o banco.

**Configuração** — chunking, modelo de embedding (com aviso de reindexação), retenção.

### 4.3 Ferramenta
Abas: Visão geral · Schema (JSON Schema com preview de como o modelo "vê" a tool) ·
**Testar** (formulário gerado do schema → request/response crus) · Usada por ·
Execuções · Configuração (credencial, timeout, rate limit, aprovação).

### 4.4 Workflow
```
┌───────────────────────────────────────────────┬─────────────────────┐
│          ┌──────────┐                         │ Nó: pesquisa_fiscal │
│          │ triagem  │ agente                  │ ───────────────────│
│          └────┬─────┘                         │ Tipo   [agente  ▾] │
│      fiscal ┌─┴─┐ juridico                    │ Agente [espec-fis▾]│
│     ┌───────┘   └───────┐                     │ Entrada            │
│ ┌───▼────┐        ┌─────▼──┐                  │  pergunta ←         │
│ │pesq.   │        │pesq.   │                  │   {{state.pergunta}}│
│ │fiscal  │        │jurídica│                  │ Saída              │
│ └───┬────┘        └────┬───┘                  │  achados ← $.achados│
│     └──────┬───────────┘                      │ Em erro [fail ▾]   │
│       ┌────▼────┐                             │                     │
│       │ juntar  │ join                        │ Limites do workflow│
│       └────┬────┘                             │  25 passos · 900 s │
│       ┌────▼──────────┐                       │  US$ 2,00          │
│       │ revisão humana│ 👤                    │                     │
│       └────┬──────────┘                       │ [Validar] [Publicar]│
│       ┌────▼────┐                             │                     │
│       │ redação │ → fim                       │                     │
│       └─────────┘                             │                     │
└───────────────────────────────────────────────┴─────────────────────┘
```
Canvas + painel de propriedades. **Validar** roda a checagem de ciclos/schemas/refs
antes de permitir publicar. Na aba Execuções, o mesmo canvas mostra o caminho real
percorrido, com nós coloridos por status e tempo em cada nó.

### 4.5 Rotina
Visão geral com próxima execução, heatmap de execuções (estilo calendário),
taxa de sucesso, duração p95 e custo. Configuração com editor de trigger
(cron com **preview das próximas 5 execuções**), template de entrada, retry,
concorrência, ações de sucesso/falha. Botões *Executar agora* e *Dry run*.

## 5. Playground

```
┌────────────────┬──────────────────────────────────┬─────────────────────────┐
│ Agente         │  Conversa                        │ Inspetor                │
│ [suporte-n1 ▾] │                                  │ ┌─ spans ─────────────┐ │
│ versão [v7  ▾] │  👤 Como pedir reembolso?        │ │ ▸ retrieval   120ms │ │
│                │                                  │ │   politicas-rh k=8  │ │
│ ⚙ overrides    │  ◆ Para solicitar reembolso você │ │ ▸ llm opus-5  2.1s  │ │
│  temp  [0.2]   │    deve abrir a solicitação em   │ │   in 4.210 out 318  │ │
│  top-k [8]     │    até 30 dias¹ …                │ │ ▸ tool abrir_ticket │ │
│                │    ─────────────────────────     │ │   430ms ✓           │ │
│ ⊞ comparar     │    ¹ Política de Viagens v4 ↗    │ └─────────────────────┘ │
│  com [v6    ▾] │                                  │ Prompt enviado  [ver]   │
│                │  👍 👎  ⟳ reexecutar  ⎘ copiar   │ Tokens 4.528 · US$0,012 │
│ ⎘ salvar como  │                                  │ Chunks usados    [ver]  │
│   caso de eval │ [digite…                   ] ⏎   │ [+ salvar como eval]    │
└────────────────┴──────────────────────────────────┴─────────────────────────┘
```

- Streaming token a token; tool calls aparecem como blocos expansíveis **durante** a
  execução.
- Citações numeradas no texto, clicáveis → abre o chunk exato.
- Modo **comparar**: duas colunas (duas versões ou dois modelos) com a mesma entrada,
  mostrando custo e latência de cada lado.
- Aprovação pendente aparece inline, com botões Aprovar/Rejeitar.
- "Salvar como caso de avaliação" transforma a interação em caso de dataset — é assim
  que os datasets crescem na prática.

## 5-A. O chat do agente (`/a/{nome}`) — construído

O playground da §5 é a bancada de quem *opera* o agente. Esta tela é o produto
para quem apenas o *usa*: o endereço que se compartilha ([ADR-0029][adr],
[ADR-0032][adr]). Ocupa a tela inteira, sem o sidebar do Hub.

```
┌───────────────┬─────────────────────────────────────────────────────────────┐
│ ▍▍▍ (voltar)  │  Planejador de Viagens Corporativas                        │
│ [Nova conversa]  monta roteiros dentro do limite de diária…               │
│                                              anthropic/claude-sonnet-5     │
│ São Paulo →   ├─────────────────────────────────────────────────────────────┤
│ Recife dia 12 │                        ┌───────────────────────────────────┐│
│ 4 msg · há 2m │                        │ Mês 12 de 2026. Limite R$ 600/dia ││
│               │                        └───────────────────────────────────┘│
│ Quantos dias  │  ⚙ agora 0ms  ⚙ calcular 0ms  ⚙ calcular 0ms  ⚙ calcular   │
│ faltam para…  │                                                             │
│ 4 msg · há 1h │  # Relatório de Viagem Corporativa                          │
│               │  ┌──────────────┬────────────┬──────────────┐               │
│               │  │ Item         │ Valor      │ Status       │               │
│               │  │ Passagem     │ R$1.200,00 │ estimativa   │               │
│               │  └──────────────┴────────────┴──────────────┘               │
│               │  US$0,0407 · 2.592 tokens                                   │
│               ├─────────────────────────────────────────────────────────────┤
│               │  [Escreva sua mensagem…                                 ] ↑ │
│               │  Enter envia · Shift+Enter quebra linha · ferramentas: …    │
└───────────────┴─────────────────────────────────────────────────────────────┘
```

- **Markdown renderizado** — título, tabela, lista, citação ([ADR-0031][adr]).
  O agente escreve tabela de custos; a tela mostra tabela. A mensagem do
  usuário continua texto puro, como foi digitada.
- **Ferramentas como chips** acima da resposta, com duração, cor de erro
  quando falham e o resultado no tooltip. Correlacionadas pelo `id` da
  chamada, porque o modelo dispara várias em paralelo ([ADR-0033][adr]).
- **Rodapé por mensagem** com custo, tokens e — quando houve — o aviso de
  `fallback`, que é o sinal de provedor primário fora do ar.
- **Turno ao vivo separado do histórico.** Só vira mensagem persistida quando
  o run fecha; durante o streaming a resposta parcial não se disfarça de
  salva. Ao terminar, a tela recarrega do servidor.
- **Agente não publicado** não abre chat: o caminho aparece esmaecido no
  catálogo, e a tela explica que o chat usa sempre a versão publicada.
- **Título da conversa** sai da primeira mensagem, cortado em 80 caracteres —
  lista sem título é indistinguível a partir da terceira conversa.

[adr]: ../05-decisoes/adr.md

## 6. Execuções e trace

Lista global com filtros (tipo, status, dono, agente, período, custo mínimo) e colunas
status/início/duração/custo/gatilho. Detalhe do run:

```
┌──────────────────────────────────────────────────────────────────────────────┐
│ Run 018f3c…   ● succeeded   3,87 s   US$ 0,0121   agente suporte-n1 v7       │
│ gatilho: rotina resumo-diario · iniciado 01/12 07:00:02      [⟳ Replay] [⋯]  │
├──────────────────────────────────────────────────────────────────────────────┤
│ Trace                                                                       │
│ workflow resumo-diario            ████████████████████████████████  3,87 s   │
│  ├ agent coletor                  ████████                           0,94 s   │
│  │   ├ retrieval politicas-rh     ██                                 0,12 s   │
│  │   └ llm opus-5                 ██████        4.210→318 tok $0,0121 0,78 s  │
│  ├ agent analista                 ██████████████                     1,71 s   │
│  │   └ llm sonnet-5 (fallback)    ████████████                       1,65 s   │
│  └ agent redator                  ██████████                         1,22 s   │
├──────────────────────────────────────────────────────────────────────────────┤
│ Span selecionado: llm opus-5                                                 │
│ [Mensagens] [Prompt cru] [Resposta] [Ferramentas] [Chunks] [Atributos]       │
└──────────────────────────────────────────────────────────────────────────────┘
```

Requisito: o inspetor mostra o **prompt exato enviado ao provedor**, incluindo o
contexto de RAG injetado. Sem isso, depurar agente é adivinhação.

## 7. Métricas

Visões: custo por dia (empilhado por modelo/time/agente), runs por status, p50/p95 de
latência, top agentes por custo e por volume, taxa de erro por provedor, cache hit
rate, consumo contra orçamento (barra por escopo). Filtro global de período e
workspace. Exportar CSV.

## 8. Aprovações

Fila com: o que foi solicitado, qual agente/run, entrada da ferramenta (JSON legível),
quem pediu, tempo restante do deadline, e os botões **Aprovar** / **Rejeitar** (com
motivo obrigatório na rejeição). Notificação no badge da barra superior.

## 9. Início (home)

Priorizar o que o usuário faz no dia a dia:
1. **Minhas entidades** (agentes/KBs/rotinas do meu time).
2. **Precisa de atenção**: aprovações pendentes, rotinas falhando, fontes com erro,
   orçamento acima de 80%, agentes `draft` parados há mais de 30 dias.
3. **Atividade recente** (últimos runs e publicações).
4. **Começar algo**: criar agente a partir de template, criar KB, conectar ferramenta.

## 10. Criação de agente (wizard)

> **Requisito do dono do produto** (2026-12-01): *"para criar um agente deve ser
> escolhido um modelo + modelo de fallback (caso haja fallback configurado). Deve ser
> setado a configuração dele."* Registrado em
> [ADR-0012](../05-decisoes/adr.md#adr-0012); os detalhamentos abaixo que vão além do
> requisito foram decididos por Claude Opus 5 e estão marcados como tal na ADR.

Quatro passos, rascunho salvo a cada avanço (fechar a aba não perde nada). O wizard é
a porta de entrada; a aba **Configuração** da entidade continua existindo para iterar
depois — *wizard para criar, editor para evoluir*.

```
  ①  Identidade  ──  ②  Modelo e configuração  ──  ③  Instruções e contexto  ──  ④  Revisar
```

### Passo 1 — Identidade

```
┌──────────────────────────────────────────────────────────────────────┐
│ ① Identidade ──── ② Modelo ──── ③ Instruções ──── ④ Revisar          │
├──────────────────────────────────────────────────────────────────────┤
│ Nome *          [ Suporte Nível 1                              ]     │
│ Identificador     suporte-nivel-1            ✎ editar               │
│ Descrição *     [ Atende dúvidas de clientes nível 1           ]     │
│                 ⓘ Aparece no catálogo e ajuda outros agentes a       │
│                   decidirem quando delegar para este.                │
│ Time dono *     [ ◫ Suporte                                  ▾]     │
│ Tags            [ cx ×] [ pt-br ×] [ +                         ]     │
│ Visibilidade    ( ) Privado  ( ) Time  (•) Workspace                 │
│                                                                      │
│                                        [Cancelar]  [Continuar →]     │
└──────────────────────────────────────────────────────────────────────┘
```

- Identificador derivado do nome, editável **só antes de salvar** (depois entra em URL
  e em API).
- Descrição é obrigatória porque é o que aparece no catálogo e o que um agente
  supervisor lê para decidir delegação — descrição vazia degrada a orquestração.

### Passo 2 — Modelo e configuração

```
┌──────────────────────────────────────────────────────────────────────────────┐
│ ① Identidade ──── ② Modelo ──── ③ Instruções ──── ④ Revisar                  │
├──────────────────────────────────────────────────────────────────────────────┤
│ MODELO PRIMÁRIO *                                                            │
│ [ 🔌 Anthropic ▸ claude-sonnet-5                                        ▾]   │
│   ├ 🔌 Anthropic          ● saudável                                         │
│   │   claude-opus-5       200k ctx · ⚒ tools · 👁 visão · $15/$75 Mtok       │
│   │   claude-sonnet-5     200k ctx · ⚒ tools · 👁 visão · $3/$15   ← padrão  │
│   │   claude-haiku-4-5    200k ctx · ⚒ tools ·          · $0.80/$4           │
│   └ 🔌 OpenRouter         ● saudável                                         │
│       anthropic/claude-sonnet-5 · openai/… · meta-llama/…                    │
│   ⊘ 🔌 Azure OpenAI       desabilitado — habilite em Configurações ↗         │
│                                                                              │
│ MODELOS DE FALLBACK (opcional, em ordem)                                     │
│ 1. ⠿ OpenRouter ▸ anthropic/claude-sonnet-5          ✓ compatível      [×]   │
│ 2. ⠿ Anthropic  ▸ claude-haiku-4-5                   ✓ compatível      [×]   │
│    [ + adicionar fallback ]                                                  │
│    ⓘ Usados em ordem quando o primário falhar por sobrecarga, limite de       │
│      taxa ou timeout. Cada troca aparece no trace.                           │
│                                                                              │
│ PARÂMETROS                                      TETOS DE EXECUÇÃO            │
│  Temperatura   [0.2] ──●────────── 0 ─ 1         Iterações máx.  [8]         │
│  Máx. tokens   [2048]  (limite: 8192)            Timeout         [60] s      │
│  Top-p         [1.00]                            Custo máx.      [US$ 0,50]  │
│  Sequências de parada  [ +                ]      ⓘ herdados do workspace ↗   │
│                                                                              │
│                                        [← Voltar]      [Continuar →]         │
└──────────────────────────────────────────────────────────────────────────────┘
```

Comportamentos obrigatórios:

| Situação | Comportamento |
|---|---|
| Nenhum provedor configurado | O passo exibe `EmptyState`: *"Nenhum provedor de IA configurado. Um administrador precisa habilitar um em Configurações → Provedores."* com link. O wizard **não** avança — e não pede credencial aqui ([ADR-0011](../05-decisoes/adr.md#adr-0011)) |
| Modelo de provedor desabilitado | Aparece **desabilitado com o motivo**, não escondido — evita o usuário procurar um modelo que "desapareceu" |
| Provedor degradado | Selecionável, com aviso âmbar *"provedor instável nas últimas 24 h — considere um fallback"* |
| Fallback incompatível | Bloqueado na seleção, com o motivo exato: *"não suporta chamada de ferramenta, exigida por este agente"* |
| Fallback igual ao primário | Bloqueado |
| `max_tokens` acima do limite do modelo | Ajustado para o limite, com aviso |
| Trocar o primário depois de escolher fallbacks | Revalida todos os fallbacks e marca os que ficaram incompatíveis |

- A lista é agrupada por provedor, mostra **contexto, capacidades e preço por Mtok** na
  própria opção, e tem busca (são dezenas de modelos via OpenRouter).
- Fallbacks são **reordenáveis por arraste** e por teclado.
- Campo com valor herdado do workspace mostra "herdado"; ao ser alterado, muda para
  "personalizado" com ação de restaurar.

### Passo 3 — Instruções e contexto

```
┌──────────────────────────────────────────────────────────────────────────────┐
│ ① Identidade ──── ② Modelo ──── ③ Instruções ──── ④ Revisar                  │
├──────────────────────────────────────────────────────────────────────────────┤
│ PROMPT DE SISTEMA *                              [ usar modelo pronto ▾ ]    │
│ ┌──────────────────────────────────────────────────────────────────────────┐ │
│ │ Você é um atendente de nível 1 da {{empresa}}.                           │ │
│ │ Responda apenas com base nos documentos fornecidos.                      │ │
│ │ Se não encontrar a resposta, diga isso e ofereça abrir um ticket.        │ │
│ └──────────────────────────────────────────────────────────────────────────┘ │
│ 412 tokens estimados · variáveis detectadas: empresa                         │
│                                                                              │
│ BASES DE CONHECIMENTO (opcional)                                             │
│  📚 politicas-rh      top-k [8]  filtros ▾   ● pronta · 1.204 chunks   [×]   │
│  📚 faq-produto       top-k [4]  filtros ▾   ⟳ indexando (62%)         [×]   │
│  [ + vincular base ]                                                         │
│                                                                              │
│ FERRAMENTAS (opcional)                                                       │
│  🔧 abrir_ticket      ✍ escrita   aprovação [humana ▾]                 [×]   │
│  🔧 buscar_pedido     👁 leitura   aprovação [automática ▾]             [×]   │
│  [ + vincular ferramenta ]                                                   │
│  ⚠ Ferramenta de escrita com aprovação automática exige confirmação no        │
│    passo final.                                                              │
│                                                                              │
│ GUARDRAILS      ☑ PII na saída   ☐ tópicos proibidos   ☐ groundedness        │
│                                        [← Voltar]      [Continuar →]         │
└──────────────────────────────────────────────────────────────────────────────┘
```

- Base ainda `indexando` pode ser vinculada, com aviso de que o retrieval virá
  incompleto até terminar.
- Modelos prontos de prompt (RAG Q&A, classificador, extrator, redator) preenchem o
  campo como ponto de partida editável.

### Passo 4 — Revisar e publicar

```
┌──────────────────────────────────────────────────────────────────────────────┐
│ ① Identidade ──── ② Modelo ──── ③ Instruções ──── ④ Revisar                  │
├──────────────────────────────────────────────────────────────────────────────┤
│ 🤖 suporte-nivel-1                                            ○ rascunho     │
│                                                                              │
│ Identidade   Suporte Nível 1 · ◫ Suporte · cx, pt-br · workspace       ✎     │
│ Modelo       Anthropic ▸ claude-sonnet-5                                ✎    │
│ Fallback     1. OpenRouter ▸ claude-sonnet-5   2. Anthropic ▸ haiku-4-5  ✎   │
│ Parâmetros   temp 0.2 · 2048 tokens · top-p 1.00                        ✎    │
│ Tetos        8 iterações · 60 s · US$ 0,50 por execução                 ✎    │
│ Contexto     2 bases (1.204 + 318 chunks) · 2 ferramentas               ✎    │
│ Guardrails   PII na saída                                               ✎    │
│                                                                              │
│ ESTIMATIVA POR EXECUÇÃO                                                      │
│  ~5.100 tokens de entrada (prompt 412 + contexto ~4.700) → US$ 0,0168        │
│  ⓘ Estimativa com top-k cheio; o custo real aparece no trace.                │
│                                                                              │
│ ⚠ Este agente nunca foi executado.                                           │
│   [ ▶ Testar no playground ]  ← necessário antes de publicar                 │
│                                                                              │
│                     [← Voltar]  [Salvar rascunho]  [Publicar v1] (desab.)    │
└──────────────────────────────────────────────────────────────────────────────┘
```

- **Publicar exige ao menos uma execução bem-sucedida no playground.** Decisão minha
  (ADR-0012): agente publicado nunca executado é a origem mais comum de incidente
  bobo, e o custo da exigência é um clique.
- "Testar no playground" abre o playground com o rascunho carregado e volta para este
  passo ao sair, com o aviso resolvido.
- A estimativa de custo é calculada a partir dos tokens do prompt + `top_k` das bases ×
  tamanho médio de chunk × preço do modelo.
- Salvar rascunho encerra o wizard; o agente aparece no catálogo como `draft`.

---

## 11. Configurações (administração)

> **Requisito do dono do produto** (2026-12-01): *"os provedores devem ser configurados
> na tela de configurações, ficando disponíveis para todos os agentes/ferramentas"* —
> [ADR-0011](../05-decisoes/adr.md#adr-0011).

Seção visível apenas a papéis `platform` e `admin`. Abas:
**Provedores · Credenciais · Padrões do workspace · Times · Orçamentos · Auditoria**.

### 11.1 Provedores

```
┌──────────────────────────────────────────────────────────────────────────────┐
│ Configurações › Provedores                            [+ Adicionar provedor] │
│ ⓘ Provedores configurados aqui ficam disponíveis para todos os agentes,      │
│   ferramentas e bases de conhecimento do workspace.                          │
├──────────────────────────────────────────────────────────────────────────────┤
│ PROVEDOR          TIPO             SAÚDE        MODELOS   EM USO POR    ATIVO│
│ 🔌 Anthropic      anthropic        ● ok  há 2m  3 de 4    12 agentes    [●─] │
│ 🔌 OpenRouter     openai_compat.   ● ok  há 2m  18 de 312  4 agentes    [●─] │
│ 🔌 Voyage         embeddings       ⚠ degradado  1 de 3     2 bases      [●─] │
│ 🔌 Azure OpenAI   openai_compat.   — nunca testado  0       —           [─○] │
└──────────────────────────────────────────────────────────────────────────────┘
```

Detalhe do provedor (drawer, três abas):

```
┌─ 🔌 Anthropic ─────────────────────────────────────────────── ● ok · há 2m ──┐
│ Conexão │ Modelos │ Em uso por                                               │
├──────────────────────────────────────────────────────────────────────────────┤
│ Tipo            anthropic                                                    │
│ URL base        (padrão do SDK)                        [editar]              │
│ Credencial      🔑 anthropic-prod  ·  env: ANTHROPIC_API_KEY                 │
│                 último uso: há 3 min            [trocar credencial]          │
│                 ⓘ O valor da chave nunca é exibido nem retornado pela API.   │
│ Capacidades     ☑ chat  ☑ tools  ☑ visão  ☑ cache de prompt  ☐ embeddings    │
│ Timeout         [60] s      Tentativas  [3]                                  │
│                                                                              │
│                        [Testar conexão]        [Salvar]                      │
└──────────────────────────────────────────────────────────────────────────────┘
```

```
┌─ Aba Modelos ───────────────────────────────── [⟳ Sincronizar catálogo] ─────┐
│ MODELO              CTX    SAÍDA   CAPAC.      $ ENTRADA  $ SAÍDA    HABIL.  │
│ claude-opus-5       200k   64k     ⚒ 👁        15,00      75,00      [●─]    │
│ claude-sonnet-5     200k   64k     ⚒ 👁         3,00      15,00      [●─] ★  │
│ claude-haiku-4-5    200k   32k     ⚒            0,80       4,00      [●─]    │
│ claude-fable-5-1    200k   32k     ⚒ 👁         1,00       5,00      [─○]    │
│ ★ padrão do workspace          preços em US$ por milhão de tokens            │
└──────────────────────────────────────────────────────────────────────────────┘
```

- **Sincronizar catálogo** busca modelos e preços no provedor (OpenRouter expõe isso
  via API); modelo novo entra **desabilitado**, para que ninguém passe a usar algo que
  não foi revisado.
- Preço editável à mão quando o provedor não informa — custo sem preço configurado
  aparece como `—` no trace, nunca como `0,00`
  ([Design system §8 · KpiTile](design-system.md)).
- Desabilitar modelo em uso: dialog de impacto listando agentes e rotinas afetados.

```
┌─ Desabilitar “claude-opus-5”? ──────────────────────────────────────────────┐
│ 3 agentes usam este modelo como primário e 1 rotina depende deles:          │
│   🤖 analista-fiscal (publicado)  → fallback: claude-sonnet-5  ✓ segue ok   │
│   🤖 redator-final   (publicado)  → sem fallback               ⚠ vai falhar │
│   🤖 revisor         (rascunho)   → sem fallback                            │
│   ⏱ resumo-diario das 07:00 chama redator-final                            │
│                                                                             │
│ Digite “claude-opus-5” para confirmar:  [                    ]              │
│                                   [Cancelar]  [Desabilitar] (desab.)        │
└─────────────────────────────────────────────────────────────────────────────┘
```

Mostrar *quem quebra* antes de confirmar é o que diferencia configuração global
administrável de configuração global perigosa.

### 11.2 Credenciais

Tabela: identificador, tipo, backend (`env`/`vault`/`aws_sm`), referência, último uso,
usada por. **Nenhuma coluna de valor** — a UI e a API expõem apenas metadados
([ADR-0007](../05-decisoes/adr.md#adr-0007)). Criar credencial é informar *onde* o
valor está, não qual é:

```
┌─ Nova credencial ───────────────────────────────────────────────────────────┐
│ Identificador *  [ openrouter-prod                              ]           │
│ Tipo             (•) Chave de API  ( ) Bearer  ( ) Basic  ( ) Header        │
│ Backend *        (•) Variável de ambiente  ( ) Vault  ( ) AWS Secrets Mgr   │
│ Referência *     [ OPENROUTER_API_KEY                           ]           │
│                  ⓘ O Hub lê o valor desta referência em tempo de execução.   │
│                    O valor não é armazenado no banco nem exibido aqui.      │
│                                      [Cancelar]  [Verificar e salvar]       │
└─────────────────────────────────────────────────────────────────────────────┘
```

"Verificar e salvar" resolve a referência e faz uma chamada mínima ao provedor,
reportando sucesso ou o erro exato — sem nunca ecoar o valor.

### 11.3 Padrões do workspace

Os valores que todo agente novo herda (e que o wizard mostra como "herdado"):
modelo padrão, modelo de embedding padrão, `temperature`, `max_tokens`, e os três tetos
da [ADR-0009](../05-decisoes/adr.md#adr-0009) — `max_iterations`, `timeout_s`,
`max_cost_usd`. Alterar aqui **não** altera agentes existentes (versões são imutáveis);
vale para os próximos. A tela diz isso explicitamente.

### 11.4 Orçamentos

Lista de budgets por escopo (workspace, time, agente, rotina) com período, limite,
gasto no período (barra de progresso) e política (`bloquear`/`avisar`). Escopo acima de
80% aparece em âmbar; estourado, em vermelho, com link para os runs que mais gastaram.

---

## 12. Requisitos transversais

| Tema | Requisito |
|---|---|
| **Acessibilidade** | Navegação por teclado completa; foco visível; contraste AA; status nunca comunicado só por cor (ícone + rótulo) |
| **Atalhos** | `⌘K` busca · `g a` agentes · `g r` runs · `⌘⏎` enviar no playground · `?` ajuda |
| **URLs** | Todo filtro e aba refletidos na URL (compartilhável, recarregável) |
| **Tempo real** | Runs e indexações atualizam via SSE, sem polling de página inteira |
| **Erro** | Toda falha mostra `type`/`detail` do Problem Details + link para o run |
| **Vazio** | Todo estado vazio explica o conceito e oferece o próximo passo |
| **Confirmação** | Ações destrutivas (arquivar, excluir fonte, reindexar) pedem confirmação com o nome digitado |
| **Internacionalização** | Textos em pt-BR, estrutura preparada para i18n; datas e moeda localizadas |
| **Responsivo** | Alvo primário desktop (≥1280px); listas e detalhes utilizáveis em tablet |
| **Performance** | Listas virtualizadas; traces grandes carregados por demanda; otimista nas edições de metadados |

## 13. Inventário de componentes

Componentes que mais se repetem — a especificação visual de cada um está em
[Design system §8](design-system.md); aqui fica a ordem de prioridade de construção:

1. `EntityHeader` (ícone, nome, slug, status, dono, tags, ações)
2. `EntityTabs`
3. `FilterBar` (busca + facetas + alternância de visualização)
4. `DataTable` (densa, ordenável, virtualizada, com linha expansível)
5. `StatusBadge` (6 estados da paleta semântica)
6. `KpiTile` (valor, delta, sparkline)
7. `TraceWaterfall` + `SpanInspector`
8. `ChatStream` (mensagens, blocos de tool, citações numeradas, token a token)
9. `GraphCanvas` (nós + arestas + painel de propriedades)
10. `CodeEditor` / `JsonEditor` (prompt, JSON Schema, templates)
11. `EmptyState`, `ErrorState`, `Skeleton`
12. `CronPicker` (com preview de próximas execuções)
13. `ApprovalCard`
14. `BindingList` (bases/ferramentas vinculadas, com configuração inline)
