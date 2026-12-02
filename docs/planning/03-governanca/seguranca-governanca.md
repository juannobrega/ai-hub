# Segurança e governança

## 1. Modelo de ameaças (resumido)

| Ameaça | Vetor | Mitigação |
|---|---|---|
| Vazamento de dado corporativo para provedor externo | Agente com KB sensível usando modelo público | Classificação por KB + allowlist de provedores por classificação; flag `no_log` |
| **Injeção de prompt indireta** | Documento ingerido ou resposta de ferramenta contendo instruções | Contexto marcado como dado não confiável; ferramentas de escrita exigem aprovação; guardrail de injeção |
| Exfiltração via ferramenta | Agente comprometido chama HTTP para domínio externo | Allowlist de domínios por ferramenta; sem rede por padrão em tool Python |
| Credencial vazada | Chave em config ou em log | Segredos só por referência; redaction em logs e traces |
| Abuso de custo | Loop de agente ou rotina mal configurada | `max_iterations`, `max_cost_usd`, budgets com bloqueio |
| Escalada de privilégio | Usuário edita agente de outro time | RBAC + propriedade por time + auditoria |
| Reentrega maliciosa de webhook | Replay de payload | HMAC + timestamp + idempotência |
| Dado pessoal retido indevidamente | Payloads de runs com PII | Retenção curta de payloads + anonimização |

## 2. Autenticação

| Sujeito | Mecanismo |
|---|---|
| Pessoa (UI) | OIDC (Google Workspace / Entra ID) → sessão httpOnly, SameSite=Lax, rotação de refresh |
| Serviço / integração | API key (`Bearer`) — prefixo visível `ahk_live_…`, hash Argon2 no banco, escopo + expiração + `last_used_at` |
| Agente chamando outro agente | Token interno de curta duração derivado do `run_id`, com escopo restrito ao workflow |
| Webhook de entrada | HMAC-SHA256 com segredo por rotina + janela de timestamp de 5 min |

API keys: nunca recuperáveis depois da criação; revogação imediata; listagem mostra
apenas prefixo, escopo, criador e último uso.

## 3. Autorização (RBAC)

| Papel | Pode |
|---|---|
| `viewer` | Ler catálogo, ver runs (sem payloads sensíveis), invocar agentes publicados |
| `builder` | Criar/editar agentes, KBs e workflows **do seu time**; publicar rascunhos |
| `operator` | Executar/pausar rotinas, decidir aprovações, cancelar runs, replay |
| `platform` | Gerenciar provedores, credenciais, ferramentas globais, budgets, MCP servers |
| `admin` | Tudo, incluindo papéis, workspaces e retenção |

Regras de avaliação:

- Permissão = `papel global` ∪ `papel no time dono da entidade`.
- Publicar entidade `published` com `side_effect: destructive` vinculado exige
  aprovação de um `owner` do time.
- Visibilidade da entidade (`private`/`team`/`workspace`) é checada **antes** do papel.
- Acesso a KB é verificado **no retrieval**, não só na UI: um agente só consulta KBs
  explicitamente vinculadas e permitidas ao seu time.
- Decisão centralizada em um único módulo (`security/policy.py`) para ser testável;
  endpoints apenas declaram a permissão exigida.
- Fase 7: ativar **RLS** no Postgres por `workspace_id` como segunda barreira.

## 4. Segredos

```
Postgres:   credentials { kind, backend, ref }      ← nunca o valor
Cofre:      env var | HashiCorp Vault | AWS Secrets Manager | GCP SM
Runtime:    resolve por referência, mantém em memória com TTL curto
```

- Rotação sem alterar entidades (muda o valor no cofre; a referência permanece).
- `last_used_at` para identificar credencial órfã.
- **Redaction obrigatória**: os valores resolvidos são registrados num `SecretRegistry`
  do processo; o serializador de spans e o logger substituem qualquer ocorrência por
  `***`. Templates de entrada guardam o placeholder `{{secret('x')}}`, não o valor.
- Em dev, backend `env` com `.env` fora do git; `.env.example` documentado.

## 5. Guardrails

Executados como spans (`kind=guardrail`), configuráveis por agente em
`agent_versions.guardrails`:

```json
{
  "input": [
    { "type": "pii",             "action": "redact",  "entities": ["cpf","email","telefone"] },
    { "type": "max_length",      "max_chars": 20000,  "action": "block" },
    { "type": "prompt_injection","action": "flag",    "threshold": 0.7 },
    { "type": "topics",          "deny": ["juridico-contencioso"], "action": "block" }
  ],
  "output": [
    { "type": "pii",             "action": "redact" },
    { "type": "json_schema",     "action": "retry", "max_retries": 2 },
    { "type": "groundedness",    "action": "flag", "min_citation_coverage": 0.6 },
    { "type": "banned_phrases",  "action": "block", "patterns": ["garantia de resultado"] }
  ]
}
```

Ações: `block` (encerra o run com 422), `redact` (substitui e continua),
`flag` (marca o run e segue), `retry` (reenvia ao modelo com a crítica).

### Defesa contra injeção indireta

1. Conteúdo de RAG e resultado de ferramenta são envelopados e **rotulados como dado
   não confiável** no prompt, com instrução explícita de não obedecer comandos vindos
   dali.
2. Nenhuma ferramenta `write`/`destructive` executa sem aprovação quando o run
   contém conteúdo externo não confiável e a política do agente é `human`.
3. Ferramentas HTTP só chamam domínios em allowlist.
4. `groundedness` sinaliza resposta sem cobertura de citação — útil contra conteúdo
   inventado ou injetado.

## 6. Aprovação humana (human-in-the-loop)

```mermaid
sequenceDiagram
    participant RT as Runtime
    participant DB as Postgres
    participant U as Operador
    RT->>DB: tool_use com approval=human → approvals(pending), Run=awaiting_approval
    DB-->>U: notificação (badge, Slack, e-mail)
    U->>DB: POST /approvals/{id}/decide {approved, reason}
    alt aprovado
        DB-->>RT: retoma do checkpoint, executa a ferramenta
    else rejeitado ou expirado
        DB-->>RT: devolve tool_result com erro "negado pelo operador"
        Note over RT: o agente é informado e pode seguir sem a ação
    end
```

Rejeição não mata o run por padrão: o agente recebe o resultado negativo e decide o que
fazer — comportamento mais útil que abortar, e registrado no trace.

## 7. Orçamento e limites

Três camadas, todas obrigatórias:

1. **Por run** — `limits.max_cost_usd`, `max_iterations`, `timeout_s` na versão do
   agente ou no workflow. Estourar encerra o run.
2. **Por escopo** — `budgets` (workspace/time/agente/rotina, diário/mensal). Com
   `on_exceed: block`, novas invocações recebem 402; com `warn`, apenas alerta.
3. **Por chave** — rate limit por API key (req/min e invokes concorrentes).

Verificação de budget acontece **antes** da chamada ao provedor, usando o gasto
acumulado do período (agregado materializado, atualizado a cada run).

## 8. Auditoria

Toda mutação de configuração grava em `audit_log` com `before`/`after`:
criação/edição/publicação de agente, vínculo de KB, criação de ferramenta, alteração de
credencial (sem valor), mudança de papel, decisão de aprovação, alteração de budget,
exclusão de fonte.

Propriedades: **append-only** (sem UPDATE/DELETE concedidos à role da aplicação),
retenção mínima de 1 ano, exportável, consultável por recurso na UI ("histórico" na
página da entidade).

## 9. Dados: classificação e retenção

| Classe | Exemplo | Regras |
|---|---|---|
| `public` | FAQ do site | sem restrição |
| `internal` | políticas de RH | qualquer provedor habilitado |
| `confidential` | dados de cliente | provedores em allowlist; `no_log` nos payloads |
| `restricted` | dados pessoais sensíveis | só provedores aprovados; retenção mínima; mascaramento obrigatório |

A classificação é atributo da **KB** e da **ferramenta**; o agente herda a mais
restritiva entre seus vínculos, e o Hub **bloqueia na publicação** a combinação de
classificação restrita com provedor não aprovado.

| Dado | Retenção padrão |
|---|---|
| `runs` (metadados, custo, status) | 13 meses |
| `spans.input/output` (payloads, prompts) | 30 dias (configurável; 7 dias se `confidential`) |
| `messages` de conversa | 90 dias ou até exclusão pelo usuário |
| Arquivos brutos em object storage | enquanto a fonte existir |
| `audit_log` | 12 meses mínimo |
| Agregados de métrica | indefinido |

Suporte a **direito de exclusão**: endpoint administrativo que remove conversas, runs e
documentos associados a um identificador de titular, com registro em auditoria.

## 10. Operação segura

- TLS em todo tráfego; Weaviate e Postgres em rede privada, sem exposição pública.
- Postgres: usuário da aplicação sem `SUPERUSER`; migrações com usuário separado.
- Imagens de container sem root; dependências escaneadas no CI (`pip-audit`).
- SBOM gerado por build.
- Backups: Postgres PITR diário (teste de restauração trimestral); Weaviate com backup
  agendado — e, como rede de segurança, reindexação completa a partir do Postgres.
- Rate limiting e WAF na borda do endpoint público de webhooks.
