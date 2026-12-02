# Decisões pendentes

> **Atualizado:** 2026-12-01 · **Mantido por:** Claude Opus 5

O que **não** posso decidir, porque depende de informação que só o dono do produto tem:
contexto organizacional, contas e chaves existentes, sistemas internos, orçamento e
prioridade de negócio. Tudo o que era decidível tecnicamente já está em
[ADRs](adr.md) — se um item aparece aqui, é porque qualquer escolha minha seria chute.

Cada item traz **minha recomendação**, para que a resposta possa ser "concordo" em vez
de uma pesquisa.

## Resumo

| # | Decisão | Bloqueia | Custo de adiar |
|---|---|---|---|
| ~~D-01~~ | ~~Caso de uso piloto~~ | — | ✅ **respondido 2026-12-02: planejamento de viagem** |
| ~~D-02~~ | ~~Contas e chaves de LLM~~ | — | ✅ **respondido 2026-12-01:** contas existem, **sem restrição** de provedor para dado interno |
| [D-03](#d-03) | Onde hospedar (qual servidor) | F8 | ✅ **parcial:** será **servidor próprio gerenciado por Coolify** ([ADR-0022](adr.md#adr-0022)). Falta apenas *qual* servidor — não bloqueia nada até F8 |
| [D-04](#d-04) | Provedor de identidade (login) | — | ⏸️ **adiado por decisão 2026-12-02**: segue com login local até alguém pedir o contrário |
| [D-05](#d-05) | Orçamento mensal de LLM | **F1** | 🟡 médio — define defaults de teto |
| ~~D-06~~ | ~~Provedor de embeddings~~ | — | ✅ **decidido por mim 2026-12-01** com base na resposta de D-02: BGE-M3 local ([ADR-0021](adr.md#adr-0021)) |
| [D-07](#d-07) | Onde o conhecimento vive hoje | **F2** | 🔴 alto — define quais conectores construir |
| [D-08](#d-08) | Há dado pessoal no conteúdo? (retenção/PII) | F2 | 🟢 **reduzido** — a parte de provedor caiu com D-02; resta retenção e redaction |
| [D-09](#d-09) | Sistemas que os agentes vão acionar | **F3** | 🟢 baixo — decidível até F3 |
| [D-10](#d-10) | Canal de notificação (Slack/Teams/e-mail) | **F5** | 🟢 baixo |
| [D-11](#d-11) | Ordem: RAG antes de multiagente? | **F2/F4** | 🟡 médio — reordena o roadmap |
| [D-12](#d-12) | Times e papéis reais | **F7** | 🟢 baixo |
| [D-13](#d-13) | Domínio e nome do serviço | **F0** | 🟢 baixo — mas barato decidir já |
| [D-14](#d-14) | Expectativa de prazo e dedicação | — | 🟡 médio — calibra o escopo das fases |

---

<a id="d-01"></a>
## ~~D-01~~ — Caso de uso piloto · ✅ RESPONDIDO

**Resposta (2026-12-02):** *"pode até ser planejamento de viagem."*

**O que isso define.** O workspace de demonstração ([ADR-0024](adr.md#adr-0024))
deixa de ser genérico e passa a ter um domínio: planejar viagem. É um caso
bom para o Hub por três razões que não são óbvias:

| Por que serve | O que exercita |
|---|---|
| Precisa de **conhecimento** — política de viagens, limites de diária, fornecedores aprovados | O RAG da F2, com citação verificável: ou o limite está no documento, ou não está |
| Precisa de **ferramentas** — buscar voo, consultar câmbio, ver agenda | O tool calling da F3, incluindo o caso de escrita com aprovação (reservar) |
| Decompõe naturalmente em **especialistas** — roteiro, orçamento, logística | O multiagente da F4, sem precisar inventar uma divisão artificial |

E tem a vantagem de **não envolver dado pessoal sensível**, o que mantém
[D-08](#d-08) reduzido e evita antecipar guardrail de PII para a F2.

**Fica em aberto, e não bloqueia nada:** se o piloto é a política de viagens
real da empresa ou o conteúdo sintético. Começo pelo sintético; trocar é
substituir os documentos da base.

<a id="d-02"></a>
## ~~D-02~~ — Contas e chaves de LLM · ✅ RESPONDIDO

**Resposta (2026-12-01):** *"tenho sim, não há restrição."*

**O que isso destrava.**

1. **F1 passa a ser verificável de verdade** — o critério de aceite ("conversar com
   streaming e ver o custo no trace") deixa de depender de mock.
2. **Fallback entre provedores fica utilizável no piloto**, que é o caso que realmente
   protege: `claude-sonnet-5` direto na Anthropic como primário e o *mesmo modelo* via
   OpenRouter como fallback. Indisponibilidade quase sempre é do caminho, não do modelo.
3. **"Sem restrição" removeu o maior bloqueio de [D-06](#d-06)** (embeddings) e metade
   de [D-08](#d-08): a dúvida sobre qual provedor pode receber documento interno
   deixou de existir.

**O que decidi a partir disso.** Que *não haver restrição* **não** é motivo para enviar
dado para fora sem necessidade. Escolhi embeddings locais ([ADR-0021](adr.md#adr-0021))
porque dispensa abrir uma terceira conta, não porque o envio seria proibido — a
diferença importa, e está registrada na ADR.

**Único detalhe pendente, e é operacional, não de decisão:** preencher
`ANTHROPIC_API_KEY` e `OPENROUTER_API_KEY` no `.env` local quando a API existir. O
`.env.example` já tem os dois campos.

<a id="d-03"></a>
## D-03 — Onde hospedar · ✅ PARCIAL (forma decidida, servidor pendente)

**Resposta (2026-12-01):** *"não sei ainda"* para o servidor, mas *"vai ser num servidor
usando o Coolify como manager de deploy... mas não vamos nos preocupar com isso, apenas
criar o docker compose."*

**O que está decidido** ([ADR-0022](adr.md#adr-0022)): **servidor próprio com Coolify**
como gerenciador de deploy. Isso tem consequência técnica real e imediata — o Coolify
implanta a partir de um `docker-compose`, então o compose **é** o artefato de deploy, não
só conveniência de desenvolvimento. Escrevi o
[`docker-compose.yml`](../../../docker-compose.yml) com essa restrição em mente.

**O que continua aberto:** *qual* servidor (o Hetzner existente, um novo, o local) e o
dimensionamento. Isso só importa em F8, e nada antes depende disso.

**Minha recomendação, para quando chegar a hora:** o mesmo servidor que já roda Coolify,
desde que tenha 8 GB de RAM livres (Postgres 2 GB, Weaviate 2–4 GB com HNSW em memória,
Redis 512 MB, app 2 GB). Weaviate é o que cresce com o acervo — é o número a observar.

<a id="d-04"></a>
## D-04 — Provedor de identidade · ⏸️ ADIADO POR DECISÃO

**Resposta (2026-12-02):** *"por ora, vamos deixar sem... depois resolvemos
isso."*

**O que fica valendo.** Login local por e-mail e senha (Argon2id), que já
existe e funciona, mais chaves de API para integração. Nada muda.

**O que isso custa, para quando a conversa voltar.** Sem provedor de
identidade não há entrada e saída automática de pessoas: quem sai da empresa
continua com acesso até alguém lembrar de desativar. Em time pequeno é
aceitável; vira problema quando o Hub passar de um punhado de usuários, ou
quando alguém de fora da plataforma precisar acessar.

**O que mantém a porta aberta.** `users.password_hash` é nulável de propósito.
Plugar OIDC é preencher o e-mail vindo do provedor e deixar o hash nulo —
não exige migração nem mexe em nada que já existe.

<a id="d-05"></a>
## D-05 — Qual o orçamento mensal de LLM?

**Contexto.** A [ADR-0009](adr.md#adr-0009) tornou tetos obrigatórios, e defini
defaults conservadores por run (`max_cost_usd 0.50`). Mas os **budgets por escopo**
(workspace, time, agente) precisam de um número real, e a política `block` vs `warn` é
decisão de negócio, não técnica.

**O que preciso saber.** Uma ordem de grandeza mensal — US$ 50? 500? 5.000? — e se
estourar deve **bloquear** ou apenas **avisar**.

**Minha recomendação.** Começar com budget de workspace deliberadamente apertado
(ex.: US$ 100/mês) e `on_exceed: block`. Em plataforma nova, o erro caro é o loop que
ninguém viu; um bloqueio incômodo na primeira semana ensina mais barato que uma fatura
surpresa. Afrouxar depois é um `UPDATE`.

---

<a id="d-06"></a>
## ~~D-06~~ — Provedor de embeddings · ✅ DECIDIDO POR MIM

**Decisão:** BGE-M3 local via `fastembed`, registrada em
[ADR-0021](adr.md#adr-0021) com `Decisor: Claude Opus 5`.

**Por que eu pude decidir isto e não os outros itens.** A resposta de
[D-02](#d-02) ("não há restrição") eliminou a única variável que eu não tinha: se
documento interno podia ou não ir para um provedor externo. Com isso, a escolha passou a
ser puramente técnica — e tem um desempate claro: BGE-M3 local é o único candidato que
**não exige abrir uma terceira conta** (nem Anthropic nem OpenRouter oferecem
embeddings), roda em CPU no volume de um piloto, e é multilíngue com bom desempenho em
português.

**O que torna a decisão reversível:** trocar o modelo de embedding é alterar
`knowledge_bases.embedding_model_id` e reindexar — procedimento já previsto em F2, com
troca atômica de tenant e sem downtime. O custo de errar aqui é uma reindexação, não uma
migração.

<a id="d-07"></a>
## D-07 — Onde o conhecimento da empresa vive hoje?

**Por que importa tanto.** F2 constrói conectores de fonte. Construí o plano com
**upload** e **URL/sitemap** no MVP e Confluence/Notion/Drive em F5 — isso foi palpite.
Se a documentação real está toda no SharePoint, o MVP não alcança o conteúdo e o piloto
morre na largada.

**O que preciso saber.** Os dois ou três lugares onde o conteúdo do caso piloto (D-01)
realmente está: intranet, Confluence, SharePoint/Teams, Google Drive, Notion,
repositório Git, pasta de rede, PDFs soltos.

**Minha recomendação.** Se a resposta for "está espalhado", começar com **upload
manual** mesmo — 50 documentos subidos à mão provam o valor em dias e revelam se a
qualidade do RAG serve, antes de investir semanas em um conector de SharePoint. O
conector certo vem depois, sabendo o que importa.

---

<a id="d-08"></a>
## D-08 — Há dado pessoal no conteúdo? · 🟢 ESCOPO REDUZIDO

**Reduzido em 2026-12-01.** A resposta de [D-02](#d-02) ("não há restrição" de
provedor) resolveu a metade mais travante desta pergunta: não preciso de allowlist de
provedor por classificação de dado para começar.

**O que resta.** Guardrail de PII e política de retenção de payloads continuam
pendentes — mas são configuração, não arquitetura, e estão em F7. Só precisam subir
para F2 se o conteúdo real (quando você escolher, em [D-01](#d-01)) tiver dado
pessoal.

**O que preciso saber.** Os documentos e as perguntas do caso piloto envolvem dado
pessoal de cliente ou colaborador? Existe política ou DPO a consultar?

**Minha recomendação.** Escolher deliberadamente um piloto **sem** dado pessoal
(política, procedimento, manual técnico). Isso remove a necessidade de antecipar
guardrail de PII, allowlist de provedor e retenção curta — e permite testar a
plataforma sem que a primeira conversa seja jurídica. Se não houver escolha, me diga:
antecipo redaction de PII e retenção de 7 dias para F2.

---

<a id="d-09"></a>
## D-09 — Que sistemas os agentes devem acionar?

**Contexto.** F3 constrói ferramentas. HTTP genérico e importador OpenAPI servem para
quase tudo, mas a prioridade entre eles depende dos sistemas reais.

**O que preciso saber.** Os sistemas que um agente precisaria **ler** ou **escrever**:
helpdesk, ERP, CRM, GitLab, Jira, banco de dados interno. E se têm API documentada.

**Minha recomendação.** Não decidir agora. Até F3 haverá dado de uso real (quais
perguntas os usuários fazem) e a prioridade ficará óbvia. Mantenho HTTP genérico +
OpenAPI como base, que cobre qualquer sistema com API REST sem código novo.

---

<a id="d-10"></a>
## D-10 — Qual canal de notificação?

**O que preciso saber.** A empresa usa Slack, Teams, ou e-mail resolve?

**Minha recomendação.** Implementar **webhook genérico + e-mail** em F5 e o conector
nativo do canal real só depois. Webhook já alcança Slack e Teams via URL de entrada,
sem dependência de app aprovado no workspace — que costuma ser o gargalo burocrático.

---

<a id="d-11"></a>
## D-11 — Mantemos RAG antes de multiagente?

**Contexto.** Você mencionou comunicação entre agentes como parte central do pedido
original, e eu coloquei isso em **F4**, depois de RAG (F2). Foi escolha minha.

**Meu raciocínio.** Multiagente sem conhecimento são agentes conversando sobre nada:
o valor de um especialista vem do que ele sabe. Além disso, RAG entrega utilidade na
primeira semana de uso, e multiagente só entrega depois que existem dois agentes bons —
que só existem depois de iteração sobre um agente bom. Há também o lado do custo:
multiagente é a feature que mais gasta token, e eu preferiria que a observabilidade de
custo (F6) estivesse mais perto quando ela chegar.

**Mantenho a recomendação de RAG primeiro.** Mas é inversão legítima: se a dor real é
orquestrar um processo de várias etapas (e não responder perguntas), F4 pode trocar de
lugar com F2 — ao custo de o MVP ficar mais longe.

**Entrego um meio-termo de graça:** o **agent-as-tool** (um agente chamar outro) é o
primeiro item de F4 e é barato. Posso antecipá-lo para o fim de F1, dando delegação
entre agentes antes do RAG, sem o peso do motor de workflow.

---

<a id="d-12"></a>
## D-12 — Quais times e papéis existem de verdade?

**Contexto.** Defini cinco papéis (`viewer`, `builder`, `operator`, `platform`,
`admin`) por dedução. Eles só viram realidade em F7.

**O que preciso saber, até F7.** Quantas pessoas vão usar o Hub, divididas em quantos
times, e se alguém além de você vai **criar** agentes (não apenas usá-los).

**Minha recomendação.** Para o piloto, dois papéis bastam: você como `admin` e todos os
outros como `viewer` que podem invocar agentes publicados. Os cinco papéis continuam
modelados; só não há por que ativar a complexidade antes de haver um segundo criador.

---

<a id="d-13"></a>
## D-13 — Nome e domínio do serviço

**Contexto.** "AI Hub" é o nome de trabalho. O domínio importa mais do que parece:
entra em URL de webhook (que terceiros vão cadastrar), cookie de sessão, CORS e
redirect de OIDC — mudar depois quebra integrações já configuradas.

**O que preciso saber.** O nome fica "AI Hub"? Qual domínio — algo como
`ai-hub.suaempresa.com.br`?

**Minha recomendação.** Decidir **antes de F0 terminar**, mesmo que provisoriamente, e
usar o mesmo nome em repositório, container e domínio. Custa um minuto agora e evita
renomeação em cascata.

---

<a id="d-14"></a>
## D-14 — Prazo e dedicação esperados

**Contexto.** Estimei F0–F8 em ~20 semanas supondo 1–2 pessoas em dedicação razoável.
Se a realidade for "algumas horas por semana", o roadmap precisa de outro recorte —
provavelmente parar no MVP (F0–F2) e tratar F3+ como opcional.

**O que preciso saber.** Quantas horas por semana, e se há data que importa (demo,
reunião, meta).

**Minha recomendação.** Tratar **F0–F2 como o projeto** e F3+ como continuação
condicionada ao piloto ter dado certo. Isso protege contra o risco número um listado em
[fases](../04-roadmap/fases-implementacao.md): escopo grande demais, nada termina.

---

## Como isso é mantido

- Item respondido **sai daqui** e vira ADR em [adr.md](adr.md), com `Decisor: Juan Pablo
  (produto)` e a resposta como base da decisão.
- Item que eu decidir por conta própria (porque a fase chegou e adiar custaria mais que
  errar) também vira ADR, com `Decisor: Claude Opus 5`, o fator que me levou à escolha e
  **o que torna a decisão reversível**. Está sinalizado no item quando é o caso —
  hoje, apenas [D-06](#d-06).
- Nada é decidido em silêncio: se eu decidir, está escrito aqui e no ADR.
