# Design system

> **Substituído em 2026-12-02 pela [ADR-0027](../05-decisoes/adr.md#adr-0027).**
>
> O dono do produto decidiu que o frontend segue o padrão visual do Lognix, o
> outro produto dele. A fonte de verdade do design passou a ser
> [`web/src/styles/tokens.css`](../../../web/src/styles/tokens.css), e não este
> documento — token em código não diverge do que está na tela.
>
> **O que mudou:** Geist no lugar de Inter; acento azul `#2060e6` no lugar de
> índigo; CSS Modules no lugar de Tailwind; shell em duas colunas, sem barra
> superior; barra de sinal com gradiente da marca no item ativo.
>
> **O que continua valendo** (e está implementado): cor é informação — status e
> ação primária, nada mais; status nunca comunicado só por cor; profundidade por
> camadas, não por sombra; densidade de sala de controle; ausência de dado é
> "—", nunca zero.

O restante deste documento descreve os princípios, que seguem válidos. Os
valores concretos de cor, espaço e tipografia estão no `tokens.css`.

---

## 1. Princípio da cor

Este é o princípio do qual todo o resto deriva:

> **Cor é informação.** Ela é usada para exatamente duas coisas: **status** e **a ação
> primária**. Tudo o mais é neutro.

Consequência prática: uma tela de catálogo com 20 agentes é cinza, e os quatro pontos
coloridos nela são justamente os quatro que precisam de atenção. Se a interface usar
cor para decorar, essa informação desaparece.

Corolário obrigatório: **status nunca é comunicado só por cor** — sempre ícone +
rótulo + cor. Cobre daltonismo, modo de alto contraste e captura de tela em preto e
branco.

---

## 2. Tokens de cor

### 2.1 Escalas primitivas

Neutro (frio, para não competir com as cores de status):

| Token | Hex | Token | Hex |
|---|---|---|---|
| `neutral-0` | `#FFFFFF` | `neutral-500` | `#64748B` |
| `neutral-50` | `#F8FAFC` | `neutral-600` | `#475569` |
| `neutral-100` | `#F1F5F9` | `neutral-700` | `#334155` |
| `neutral-200` | `#E2E8F0` | `neutral-800` | `#1E293B` |
| `neutral-300` | `#CBD5E1` | `neutral-900` | `#0F172A` |
| `neutral-400` | `#94A3B8` | `neutral-950` | `#020617` |

Marca (índigo — a única cor de ação):

| Token | Hex |
|---|---|
| `brand-50` | `#EEF2FF` |
| `brand-100` | `#E0E7FF` |
| `brand-300` | `#A5B4FC` |
| `brand-500` | `#6366F1` |
| `brand-600` | `#4F46E5` |
| `brand-700` | `#4338CA` |

Status:

| Família | 50 | 500 | 600 | 700 |
|---|---|---|---|---|
| `success` (esmeralda) | `#ECFDF5` | `#10B981` | `#059669` | `#047857` |
| `progress` (azul-céu) | `#F0F9FF` | `#0EA5E9` | `#0284C7` | `#0369A1` |
| `warning` (âmbar) | `#FFFBEB` | `#F59E0B` | `#D97706` | `#B45309` |
| `danger` (vermelho) | `#FEF2F2` | `#EF4444` | `#DC2626` | `#B91C1C` |

> **Por que `progress` é azul-céu e não índigo:** a marca já é índigo. Um estado
> "executando" em índigo competiria visualmente com o botão primário na mesma tela. O
> azul-céu é claramente outro tom, e o par índigo/céu continua legível em tema escuro.

### 2.2 Tokens semânticos

Componentes consomem **estes**, nunca a escala primitiva.

| Token | Claro | Escuro |
|---|---|---|
| `--bg-canvas` | `neutral-50` | `neutral-950` |
| `--bg-surface` | `neutral-0` | `neutral-900` |
| `--bg-raised` | `neutral-0` | `neutral-800` |
| `--bg-subtle` | `neutral-100` | `neutral-800` |
| `--bg-hover` | `neutral-100` | `#1B2638` |
| `--bg-selected` | `brand-50` | `#1E2449` |
| `--border` | `neutral-200` | `neutral-700` |
| `--border-strong` | `neutral-300` | `neutral-600` |
| `--fg` | `neutral-900` | `neutral-50` |
| `--fg-muted` | `neutral-600` | `neutral-400` |
| `--fg-subtle` | `neutral-500` | `neutral-500` |
| `--fg-on-solid` | `neutral-0` | `neutral-0` |
| `--brand` | `brand-600` | `brand-500` |
| `--brand-hover` | `brand-700` | `brand-300` |
| `--focus-ring` | `brand-600` | `brand-300` |

### 2.3 Paleta de status (fonte única)

Mapeamento canônico de **todo** estado do sistema. Qualquer status novo escolhe uma
destas seis linhas — não cria uma sétima.

| Estado visual | Estados do sistema | Cor | Ícone (Lucide) |
|---|---|---|---|
| **Neutro** | `draft`, `pending`, `queued`, `empty`, `disabled` | neutro | `Circle` / `CircleDashed` |
| **Sucesso** | `succeeded`, `published`, `ready`, `ok`, `approved` | `success` | `CircleCheck` |
| **Em progresso** | `running`, `indexing`, `syncing` | `progress` | `LoaderCircle` (girando) |
| **Atenção** | `awaiting_approval`, `stale`, `degraded`, `warn` | `warning` | `CircleAlert` |
| **Erro** | `failed`, `error`, `timeout`, `deprecated`, `rejected` | `danger` | `CircleX` |
| **Inativo** | `cancelled`, `archived`, `skipped`, `expired` | neutro + texto `--fg-subtle` | `CircleSlash` |

> **Por que "Inativo" não ganhou uma cor própria** (ex.: roxo): roxo em uma tabela de
> runs leria como "um tipo de aviso", quando o significado é "isto não aconteceu, e
> está tudo bem". Cinza com ícone de bloqueio diz isso sem roubar atenção — e preserva
> a regra de que cor colorida sempre significa "olhe aqui".

Uso: `bg-{família}-50` + `text-{família}-700` + `border-{família}-500/20` no tema claro;
no escuro, `bg-{família}-500/10` + `text-{família}-300`.

---

## 3. Tipografia

| Fonte | Uso | Por quê |
|---|---|---|
| **Inter** | Toda a interface | Projetada para tela; altura-x grande (legível em 12–13px, que esta UI usa muito); **`font-feature-settings: "tnum"`** dá números tabulares — colunas de custo e duração alinham por casa decimal |
| **JetBrains Mono** | Prompt, JSON, IDs, trechos de chunk, logs | Distingue `0/O` e `1/l/I`, essencial para ler UUID e payload |

Escala (tamanho/entrelinha/peso):

| Token | Valor | Uso |
|---|---|---|
| `display` | 24/32/600 | Título de página de catálogo |
| `h1` | 20/28/600 | Nome da entidade no header |
| `h2` | 16/24/600 | Título de seção, de card |
| `h3` | 14/20/600 | Rótulo de grupo, cabeçalho de tabela |
| `body` | 14/20/400 | Padrão |
| `body-sm` | 13/18/400 | Célula de tabela densa, descrição secundária |
| `caption` | 12/16/400 | Metadado, ajuda, timestamp |
| `mono` | 13/20/400 | Código e identificadores |
| `mono-sm` | 12/18/400 | ID em célula de tabela |

Regras: largura de leitura máxima de **72ch** em texto corrido (descrição, changelog);
truncamento com `…` e `title` completo em nome e slug; **nunca** justificar.

---

## 4. Espaço, raio, sombra, densidade

**Espaçamento** — base 4px: `1`=4 · `2`=8 · `3`=12 · `4`=16 · `5`=20 · `6`=24 ·
`8`=32 · `10`=40 · `12`=48 · `16`=64.

**Raio:** `sm`=4 (badge, input) · `md`=6 (botão, card) · `lg`=8 (dialog, painel) ·
`xl`=12 (drawer) · `full` (avatar, pill).

**Sombra** (discreta — profundidade vem de borda, não de sombra):
- `xs`: `0 1px 2px rgb(15 23 42 / .05)`
- `sm`: `0 1px 3px rgb(15 23 42 / .08), 0 1px 2px rgb(15 23 42 / .04)`
- `md`: `0 4px 12px rgb(15 23 42 / .08), 0 2px 4px rgb(15 23 42 / .04)`
- `lg`: `0 12px 32px rgb(15 23 42 / .12)` — só dialog e popover

No tema escuro, sombra quase não funciona: a separação vem de `--border` e de
`--bg-raised`.

**Densidade e dimensões fixas:**

| Elemento | Valor |
|---|---|
| Altura de linha de tabela | **36px** padrão · **28px** compacto (alternável, persistido por usuário) |
| Altura de controle | `sm` 28 · `md` 32 · `lg` 36 |
| Barra superior | 48px |
| Lateral | 240px · 56px colapsada |
| Padding de conteúdo | 24px |
| Alvo de toque mínimo | 32×32 (desktop-first; ver §9) |

> **Por que 36px e não 48px:** uma tela de 900px útil mostra 24 linhas a 36px contra 18
> a 48px. Em catálogo e em lista de runs, ver um terço mais de itens sem rolar é ganho
> real de trabalho. Modo compacto existe para quem opera o dia inteiro em traces.

---

## 5. Movimento

| Token | Duração | Uso |
|---|---|---|
| `fast` | 120ms | hover, foco, estado de botão |
| `base` | 180ms | abrir dropdown, expandir linha, trocar aba |
| `slow` | 240ms | drawer, dialog |

Easing: `cubic-bezier(.16,1,.3,1)` (ease-out) na entrada; linear na saída.
Animação contínua existe em **um** lugar: o spinner de `running`.
`@media (prefers-reduced-motion: reduce)` desliga transições e congela o spinner em
estado estático.

**Regra sobre streaming:** o texto que chega token a token no playground **não** anima —
aparece. Animar cada token produz tremor ilegível.

---

## 6. Elevação (z-index)

`base` 0 · `sticky` 10 (cabeçalho de tabela, barra de ação) · `dropdown` 20 ·
`overlay` 30 · `dialog` 40 · `toast` 50 · `tooltip` 60.

---

## 7. Iconografia

**Lucide**, traço 1.5px, tamanho 16px em linha de texto e 20px em navegação.

Ícone canônico por entidade (usado em **toda** menção àquela entidade — navegação,
tabela, header, grafo, busca):

| Entidade | Ícone |
|---|---|
| Agente | `Bot` |
| Base de conhecimento | `Library` |
| Ferramenta | `Wrench` |
| Workflow | `Workflow` |
| Rotina | `Clock` |
| Provedor | `Plug` |
| Modelo | `Cpu` |
| Execução (run) | `Activity` |
| Trace / span | `ListTree` |
| Aprovação | `ShieldCheck` |
| Credencial | `KeyRound` |
| Time | `Users` |
| Avaliação | `FlaskConical` |
| Métricas | `ChartLine` |
| Auditoria | `ScrollText` |

Consistência de ícone é o que faz um portal com 15 tipos de entidade ficar navegável.

---

## 8. Componentes

### Button

| Variante | Aparência | Quando |
|---|---|---|
| `primary` | fundo `--brand`, texto `--fg-on-solid` | **Uma por tela.** Ação principal |
| `secondary` | fundo `--bg-surface`, borda `--border-strong` | Ações de apoio |
| `ghost` | sem fundo nem borda; `--bg-hover` no hover | Barra de ferramentas, ícone |
| `destructive` | fundo `danger-600` | Arquivar, excluir, revogar |
| `link` | texto `--brand`, sublinhado no hover | Navegação em texto |

Estados: hover, active, **focus-visible** (anel 2px `--focus-ring` + offset 2px),
disabled (`opacity .5`, cursor padrão), **loading** (spinner substitui o ícone, largura
preservada para não deslocar o layout).

### StatusBadge

Pill: ícone 14px + rótulo em `caption`, altura 20px, raio `full`. Cores da §2.3.
Sempre com rótulo textual — ponto colorido sozinho é proibido fora de tabela, e mesmo
em tabela leva `aria-label`.

### DataTable

O componente mais importante do produto.

- Cabeçalho `sticky`, `h3`, `--bg-subtle`.
- Linha com `--bg-hover` no hover; clique navega; **linha expansível** para detalhe
  secundário (ex.: documentos que falharam numa fonte).
- Números alinhados à direita com `tnum`; datas relativas ("há 2 h") com data absoluta
  no `title`.
- Ordenação por coluna, seleção múltipla com ação em lote, colunas ocultáveis.
- Virtualização acima de 100 linhas.
- Vazio, carregando (skeleton com a **mesma altura de linha**, para não haver salto) e
  erro são variantes do próprio componente, não telas separadas.

### EntityHeader

Ícone da entidade + `h1` nome + slug em `mono-sm` + `StatusBadge` + descrição em
`body` (`--fg-muted`) + linha de metadados em `caption` (dono, tags, última alteração) +
ação primária + menu `⋯`. Idêntico nas cinco entidades de catálogo — é o que torna o
portal previsível.

### KpiTile

Rótulo em `caption` (`--fg-subtle`), valor em `display` com `tnum`, delta com seta e cor
de status, sparkline opcional de 40px. Zero é `0`, **não** `—`; ausência de dado é `—`
com tooltip explicando. Confundir os dois é mentir no dashboard.

### Input · Select · Combobox

Altura 32px, borda `--border`, foco com anel. Rótulo acima (nunca *placeholder* como
rótulo). Erro: borda `danger-500` + mensagem em `caption` abaixo, com `aria-describedby`.
Seletor de modelo e de entidade usa **Combobox** com busca, agrupado por provedor, e
item desabilitado mostra o **motivo** ao lado em vez de desaparecer
([ADR-0011](../05-decisoes/adr.md#adr-0011)).

### Tabs

Sublinhado de 2px na aba ativa, não pill. Estado na URL. Contador no rótulo quando
útil (`Execuções 1.240`).

### Dialog · Drawer · Toast

Dialog para confirmação e formulário curto (max 520px). Drawer lateral (480px) para
inspecionar sem perder o contexto da lista — usado em chunk, span e documento.
Toast no canto inferior direito, 5 s, com ação de desfazer quando existir.
**Confirmação destrutiva exige digitar o nome da entidade.**

### CodeEditor

CodeMirror 6. Prompt: realce das variáveis `{{...}}` em `--brand`, contador de tokens
estimado no rodapé, dobra de seção. JSON: lint em tempo real, dobra, validação contra
schema quando houver.

### TraceWaterfall

Barra por span, largura proporcional à duração, cor pelo **tipo** de span (não pelo
status — o status vai no ícone à esquerda):

| Tipo | Cor |
|---|---|
| `llm` | `brand-500` |
| `retrieval` | `progress-500` |
| `tool` | `warning-500` |
| `guardrail` | `neutral-400` |
| `agent` / `workflow_step` | `neutral-600` (contêiner) |

Indentação por aninhamento, duração à direita em `mono-sm`, clique seleciona o span no
inspetor. Span com erro ganha borda `danger-600`.

### ChatStream

Mensagem do usuário alinhada à direita em `--bg-subtle`; do agente à esquerda sem
fundo (texto longo lê melhor sem caixa). Bloco de tool call: colapsável, `mono`,
ícone `Wrench`, duração e status. Citação: superscript `¹` clicável → abre o chunk no
drawer. Rodapé da mensagem: 👍/👎, copiar, reexecutar, custo e tokens em `caption`.

### EmptyState · ErrorState · Skeleton

`EmptyState`: ícone da entidade em `--fg-subtle`, uma frase explicando **o conceito**
(não "nenhum item encontrado"), e a ação que resolve. `ErrorState`: `type` e `detail` do
Problem Details + botão de tentar novamente + link para o run quando houver.
`Skeleton`: blocos `--bg-subtle` com a geometria final exata.

---

## 9. Acessibilidade

Compromissos verificáveis, não intenções:

1. **Contraste** WCAG AA: 4.5:1 em texto normal, 3:1 em texto ≥18px e em borda de
   controle. Os pares de token da §2.2 foram escolhidos para satisfazer isso nos dois
   temas — e entram em teste automatizado de contraste no CI.
2. **Teclado**: todo fluxo completável sem mouse, incluindo o canvas de workflow
   (seleção e edição de nó por teclado; o arraste é conveniência, não requisito).
3. **Foco sempre visível** — anel de 2px com offset. Nunca `outline: none` sem
   substituto.
4. **Estado nunca só por cor** (§1).
5. **Região viva** (`aria-live="polite"`) para resposta em streaming, para que leitor
   de tela acompanhe sem reler a página.
6. **Rótulo em todo controle**; ícone sem texto sempre com `aria-label` e tooltip.
7. `prefers-reduced-motion` respeitado (§5).

---

## 10. Atalhos de teclado

| Atalho | Ação |
|---|---|
| `⌘K` / `Ctrl+K` | Busca global |
| `g` `a` / `b` / `f` / `w` / `r` | Ir para Agentes / Bases / Ferramentas / Workflows / Rotinas |
| `g` `e` | Ir para Execuções |
| `/` | Focar o filtro da lista atual |
| `⌘⏎` | Enviar no playground |
| `j` / `k` | Próximo / anterior na lista |
| `⏎` | Abrir item selecionado |
| `Esc` | Fechar dialog/drawer |
| `?` | Lista de atalhos |

---

## 11. O que este design deliberadamente não faz

| Não faz | Por quê |
|---|---|
| Gradiente, vidro, sombra pronunciada | Reduz legibilidade de texto pequeno e envelhece rápido; profundidade vem de borda |
| Ilustração ou mascote | Portal de operação; espaço gasto com ilustração é espaço não gasto com dado |
| Cor de marca em cabeçalho ou lateral | A navegação é constante na tela; fundo colorido permanente compete com o status das linhas |
| Card grande com muito respiro no catálogo | Mostra menos itens e esconde a comparação entre eles, que é o motivo de a lista existir |
| Animação de entrada em lista ou gráfico | Atrasa a leitura e irrita na décima visita |
| Modo mobile completo | Alvo é desktop ≥1280px. Tablet precisa ser utilizável (listas e detalhes); celular, apenas não quebrado |
| Troca de tema automática por horário | Segue `prefers-color-scheme` do sistema, com override manual persistido |
