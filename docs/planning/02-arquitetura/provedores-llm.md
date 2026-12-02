# Provedores de LLM

## 1. Objetivo

Nenhum módulo de domínio (runtime, orquestração, RAG) deve conhecer um SDK de
fornecedor. Toda inferência passa por uma interface única, o que permite:

- adicionar provedor novo escrevendo **apenas um adapter**;
- trocar o modelo de um agente sem alterar código;
- fazer fallback automático em erro/rate-limit;
- atribuir custo de forma uniforme.

**Provedores da primeira entrega:** `anthropic` e `openrouter`.

## 2. Interface

```python
# ai_hub/providers/base.py
from typing import AsyncIterator, Protocol, Sequence

class ChatProvider(Protocol):
    async def chat(self, req: ChatRequest) -> ChatResponse: ...
    def stream(self, req: ChatRequest) -> AsyncIterator[ChatEvent]: ...

class EmbeddingProvider(Protocol):
    async def embed(self, texts: Sequence[str], *, model: str,
                    input_type: str = "document") -> list[list[float]]: ...

class RerankProvider(Protocol):
    async def rerank(self, query: str, docs: Sequence[str], *,
                     model: str, top_n: int) -> list[tuple[int, float]]: ...
```

### Tipos canônicos

```python
class ChatRequest(BaseModel):
    model_ref: str                     # resolvido a partir de models.model_ref
    system: str | None = None
    messages: list[Message]            # role: user|assistant|tool
    tools: list[ToolSchema] = []       # JSON Schema neutro
    tool_choice: Literal["auto","none","required"] | str = "auto"
    max_tokens: int = 4096
    temperature: float | None = None
    top_p: float | None = None
    stop: list[str] = []
    response_format: dict | None = None   # JSON Schema para saída estruturada
    cache_hints: list[CacheHint] = []     # prefixos elegíveis a prompt caching
    metadata: dict = {}                   # run_id, agent_id (correlação)

class ChatResponse(BaseModel):
    text: str | None
    tool_calls: list[ToolCall]
    finish_reason: Literal["stop","length","tool_use","content_filter","error"]
    usage: Usage          # tokens_in, tokens_out, cache_read, cache_write
    raw: dict             # resposta bruta do provedor (debug no trace)
```

### Eventos de streaming (normalizados)

| Evento | Payload |
|---|---|
| `message_start` | `{model, provider}` |
| `text_delta` | `{text}` |
| `tool_call_start` | `{id, name}` |
| `tool_call_delta` | `{id, partial_json}` |
| `tool_call_end` | `{id, arguments}` |
| `usage` | `{tokens_in, tokens_out, cache_read}` |
| `message_end` | `{finish_reason}` |
| `error` | `{type, message, retryable}` |

O runtime consome **apenas** esses eventos; a tradução a partir do formato nativo de
cada provedor é responsabilidade do adapter. O mesmo contrato é reemitido na API como
SSE (ver [API](api.md)).

## 3. Adapters

### 3.1 Anthropic

- SDK oficial `anthropic` (`AsyncAnthropic`), versão **2.x**.
- **Catálogo consultável:** `client.models.list()` existe e devolve
  identificadores e nomes — *não* devolve preço nem janela de contexto. O Hub
  sincroniza a partir dele e deixa preço/contexto nulos até revisão manual
  (aparecem como "—", nunca como zero).
- Mapeamento: `system` é parâmetro separado (não é mensagem); blocos de conteúdo
  `text` / `tool_use` / `tool_result`; streaming por eventos SSE nativos.
- **Prompt caching**: aplicar `cache_control` ao final do bloco de sistema e do
  contexto de RAG quando o prefixo for grande e estável — reduz custo e latência em
  agentes com instruções longas.
- Modelos de referência para *bootstrap* (quando ainda não há chave):
  `claude-opus-5`, `claude-sonnet-5`, `claude-fable-5-1`,
  `claude-haiku-4-5-20251001`. **Esta lista envelhece** — na verificação de
  2026-12-02 o catálogo do OpenRouter já listava `claude-opus-5.5`,
  `claude-sonnet-5.5`, `claude-haiku-5.5` e `claude-fable-5.2`. Sincronize pelo
  `models.list()` assim que houver credencial.
- Erros tratados: `overloaded_error`, `rate_limit_error` (retry com jitter),
  `invalid_request_error` (não retentável).

### 3.2 OpenRouter

- API **compatível com OpenAI**: usar o SDK `openai` com
  `base_url="https://openrouter.ai/api/v1"`.
- `model_ref` inclui o namespace do fornecedor: `anthropic/claude-opus-5`,
  `openai/gpt-...`, `meta-llama/...`.
- Headers recomendados: `HTTP-Referer` e `X-Title` (atribuição do app).
- Permite **roteamento/fallback próprio** do OpenRouter via `extra_body`
  (`{"models": [...], "route": "fallback"}`) — usamos isso apenas quando o fallback
  configurado no agente aponta para modelos do mesmo provedor.
- **Catálogo público:** `GET /api/v1/models` responde **sem autenticação** —
  465 modelos na verificação de 2026-12-02, com contexto, preço por token e
  `supported_parameters` (de onde sai `supports_tools`). Dá para popular o
  catálogo antes de existir qualquer chave.
- **Atenção ao usar `/models` como health check:** ele responde `200` até com
  chave inválida. A verificação de credencial usa `GET /api/v1/key`, que
  responde `401` — confirmado por teste.
- Preço vem **por token**; o Hub trabalha por milhão. Preço ausente vira
  `NULL`, nunca `0`.

> **Importante:** OpenRouter cobre *chat*, não *embeddings*. O provedor de embeddings
> é configurado separadamente.

### 3.3 Embeddings

Configurado por KB (`knowledge_bases.embedding_model_id`), independente do provedor de
chat. Opções previstas:

| Opção | Quando usar |
|---|---|
| **Voyage AI** (ex.: `voyage-3.5`) | Qualidade alta em RAG; recomendado pela Anthropic |
| **OpenAI** (`text-embedding-3-large/small`) | Já disponível em muitos ambientes |
| **Local** (`fastembed` / BGE-M3 / E5-multilingual) | Dev offline, dado sensível, custo zero |

Regras:

- O modelo de embedding **faz parte da identidade do índice**. Trocá-lo exige
  reindexação completa (job de migração, sem downtime: índice novo em tenant paralelo,
  troca atômica do ponteiro).
- Diferenciar `input_type` de documento e de query quando o modelo suportar.
- Lote com limite de tokens e retry por item para não perder uma ingestão inteira
  por causa de um documento.

## 4. Registry e roteamento

```python
# ai_hub/providers/registry.py
class ProviderRegistry:
    """Resolve um model_id (uuid) do catálogo em um adapter configurado."""
    async def chat_for(self, model_id: UUID) -> tuple[ChatProvider, str]: ...
    async def embeddings_for(self, model_id: UUID) -> tuple[EmbeddingProvider, str]: ...
```

Fluxo de resolução:

```
agent_version.model_id
   → models (model_ref, limites, preço)
      → providers (kind, base_url, credential_id)
         → credentials (backend, ref) → cofre → cliente instanciado (pool/cache)
```

### Política de fallback

```mermaid
flowchart LR
    A[Chamada no modelo primário] -->|ok| Z[Resposta]
    A -->|429 / 529 / timeout| B{Retries esgotados?}
    B -->|não| A
    B -->|sim| C{fallback_model_ids?}
    C -->|sim| D[Próximo modelo<br/>registra span de fallback] --> A
    C -->|não| E[Run = failed<br/>erro normalizado]
```

- Retry: 3 tentativas, backoff exponencial com jitter, apenas para erros marcados
  `retryable`.
- Cada troca de modelo gera um span `llm` próprio, com `attributes.fallback_from`.
- **Circuit breaker** por provedor: após N falhas consecutivas, marcar
  `providers.health_status = degraded` e preferir o fallback por um intervalo.

### Erros normalizados

| Tipo | Retentável | Origem típica |
|---|---|---|
| `rate_limited` | sim | 429 |
| `overloaded` | sim | 529 / 503 |
| `timeout` | sim | rede |
| `context_length_exceeded` | não | prompt grande demais → compactar contexto |
| `content_filtered` | não | moderação do provedor |
| `invalid_request` | não | schema de tool inválido, parâmetro não suportado |
| `auth_failed` | não | credencial inválida/expirada |
| `budget_exceeded` | não | guardrail interno de custo |

## 5. Contabilização de custo

```
cost_usd = tokens_in/1e6 * price_in_per_mtok
         + tokens_out/1e6 * price_out_per_mtok
         + cache_write/1e6 * price_cache_write
         - desconto de cache_read (quando aplicável)
```

- Calculado **por span** `llm` e agregado no `run`.
- Preços vêm de `models`; se nulos, o span registra `cost_usd = NULL` e a UI mostra
  "custo não configurado" em vez de zero (zero mentiria no dashboard).
- Quando o provedor devolve custo real (OpenRouter expõe *generation cost*), gravar o
  valor do provedor em `attributes.provider_cost_usd` e usá-lo preferencialmente.

## 6. Como adicionar um provedor

1. Criar `ai_hub/providers/<nome>.py` implementando `ChatProvider` (e/ou embeddings).
2. Registrar o `kind` no factory do registry (`providers/registry.py`).
3. Registrar o provedor na UI (`Configurações → Provedores`) e sincronizar o
   catálogo de modelos.
4. Acrescentar um caso em `tests/providers/conftest.py::CASES`.

A suíte `tests/providers/test_contract.py` roda o **mesmo conjunto de casos**
contra todo adapter: texto, chamada de ferramenta, streaming de ambos,
concordância entre `chat()` e `stream()`, contagem de tokens e classificação de
cada código de erro. Se ela passar, o resto do sistema não precisa saber que o
provedor existe — esse é o critério de aceite do design, e há um teste que o
verifica automaticamente (`test_dominio_nao_importa_sdk_de_fornecedor`).

### Armadilha de teste: os SDKs usam `httpx2`, não `httpx`

Os SDKs da Anthropic (2.x) e da OpenAI (3.x) passaram a usar **`httpx2`**.
Bibliotecas de mock que monkeypatcham o `httpx` — respx incluído —
**silenciosamente não interceptam nada**: a chamada vai para a internet de
verdade e o teste falha por motivo errado (ou "passa" gastando token).

Por isso os adapters aceitam `http_client` no construtor e os testes injetam um
`httpx2.MockTransport`. Além de tornar o teste determinístico, a costura serve
em produção para configurar pool e proxy sem tocar no adapter.
