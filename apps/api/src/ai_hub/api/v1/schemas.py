"""Schemas de entrada e saída da API v1."""

from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    field_validator,
    model_validator,
)

SLUG_PATTERN = r"^[a-z0-9]+(?:-[a-z0-9]+)*$"


def _normalize_identity_email(value: str) -> str:
    value = value.strip().lower()
    local, _, domain = value.partition("@")
    if not local or not domain or "." not in domain:
        raise ValueError("endereço de e-mail inválido")
    return value


# E-mail usado como IDENTIDADE (login, usuário). Normaliza e exige formato
# plausível, mas não aplica a política de entregabilidade do `email-validator`
# — que rejeita TLDs de uso especial como `.local`, legítimos numa instalação
# interna. `EmailStr` continua valendo onde o endereço precisa ser entregável
# de fato (contato de time, destinatário de notificação).
EmailAddress = Annotated[str, AfterValidator(_normalize_identity_email)]


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ─── Autenticação ───────────────────────────────────────────────────────────


class LoginRequest(BaseModel):
    email: EmailAddress
    password: str = Field(min_length=1)


class PasswordChange(BaseModel):
    current_password: str = Field(min_length=1)
    new_password: str = Field(min_length=12, max_length=200)


class UserOut(ORMModel):
    id: UUID
    email: str
    display_name: str
    role: str
    avatar_url: str | None = None
    last_login_at: datetime | None = None


class PrincipalOut(BaseModel):
    kind: str
    role: str
    workspace_id: UUID
    user: UserOut | None = None


# ─── Times ──────────────────────────────────────────────────────────────────


class TeamCreate(BaseModel):
    slug: str = Field(pattern=SLUG_PATTERN, min_length=2, max_length=100)
    name: str = Field(min_length=2, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    contact_email: EmailStr | None = None

    @field_validator("name")
    @classmethod
    def _strip(cls, v: str) -> str:
        return v.strip()


class TeamUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    contact_email: EmailStr | None = None


class TeamOut(ORMModel):
    id: UUID
    slug: str
    name: str
    description: str | None
    contact_email: str | None
    member_count: int = 0
    created_at: datetime


# ─── Workspace ──────────────────────────────────────────────────────────────


class WorkspaceSettingsStored(BaseModel):
    """Contrato do JSONB `workspaces.settings`.

    O modelo de dados exige schema Pydantic para todo campo JSONB: sem ele, o
    JSONB viraria desculpa para dado sem contrato. Campos ausentes caem nos
    defaults de ambiente.
    """

    model_config = ConfigDict(extra="ignore")

    max_iterations: int | None = Field(default=None, ge=1, le=100)
    timeout_s: int | None = Field(default=None, ge=1, le=3600)
    max_cost_usd: float | None = Field(default=None, gt=0)


class WorkspaceDefaults(BaseModel):
    """Valores que todo agente novo herda (ADR-0009, ADR-0012)."""

    max_iterations: int
    timeout_s: int
    max_cost_usd: float


class WorkspaceOut(ORMModel):
    id: UUID
    slug: str
    name: str
    defaults: WorkspaceDefaults


# ─── Paginação ──────────────────────────────────────────────────────────────


class Page[T](BaseModel):
    data: list[T]
    next_cursor: str | None = None
    total: int | None = None


# ─── Credenciais ────────────────────────────────────────────────────────────
# A API expõe apenas METADADOS. Nenhum endpoint retorna o valor de um segredo,
# e não existe campo para enviá-lo: informa-se *onde* ele está (ADR-0007).


class CredentialCreate(BaseModel):
    """Criação de credencial.

    `secret` é **somente escrita**: é cifrado na recepção e nenhum endpoint o
    devolve. Para backend externo, informe `ref` em vez de `secret`.
    """

    slug: str = Field(pattern=SLUG_PATTERN, min_length=2, max_length=100)
    name: str = Field(min_length=2, max_length=200)
    kind: Literal["api_key", "bearer", "basic", "header", "oauth2"] = "api_key"
    backend: Literal["db", "env", "vault", "aws_sm", "gcp_sm"] = "db"
    secret: str | None = Field(default=None, min_length=1, max_length=8000)
    ref: str | None = Field(default=None, max_length=500)
    """Onde o valor está, para backend externo: variável de ambiente, caminho
    no cofre. Ignorado quando `backend="db"`."""

    @model_validator(mode="after")
    def _coerente(self) -> "CredentialCreate":
        if self.backend == "db" and not self.secret:
            raise ValueError("backend 'db' exige o campo 'secret'")
        if self.backend != "db" and not self.ref:
            raise ValueError(f"backend '{self.backend}' exige o campo 'ref'")
        return self


class CredentialUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    secret: str | None = Field(default=None, min_length=1, max_length=8000)
    """Rotação: substitui o valor guardado. Nunca é devolvido."""
    ref: str | None = Field(default=None, max_length=500)


class CredentialOut(ORMModel):
    id: UUID
    slug: str
    name: str
    kind: str
    backend: str
    ref: str | None
    hint: str | None
    """Dica do valor — prefixo e últimos caracteres. Suficiente para conferir
    qual chave foi configurada, insuficiente para usá-la."""
    last_used_at: datetime | None
    resolvable: bool = False
    """Se o valor pode ser lido agora. Falso aponta variável ausente ou chave
    de cifragem trocada antes de uma chamada de produção descobrir."""
    resolve_error: str | None = None
    used_by_providers: int = 0


# ─── Provedores ─────────────────────────────────────────────────────────────


ProviderKind = Literal["anthropic", "openrouter", "openai", "custom"]


class ProviderCreate(BaseModel):
    """Tudo em um formulário: tipo, chave e ordem de tentativa.

    `api_key` é somente escrita — cria a credencial cifrada automaticamente, de
    modo que configurar um provedor não exija passar antes pela tela de
    credenciais nem tocar em variável de ambiente.
    """

    slug: str = Field(pattern=SLUG_PATTERN, min_length=2, max_length=100)
    kind: ProviderKind
    display_name: str = Field(min_length=2, max_length=200)
    base_url: str | None = Field(default=None, max_length=500)
    api_key: str | None = Field(default=None, min_length=1, max_length=8000)
    credential_id: UUID | None = None
    """Alternativa ao `api_key`: reaproveitar credencial já registrada."""
    priority: int = Field(default=100, ge=1, le=9999)
    config: dict[str, object] = Field(default_factory=dict)
    enabled: bool = True

    @model_validator(mode="after")
    def _coerente(self) -> "ProviderCreate":
        if self.kind == "custom" and not self.base_url:
            raise ValueError("provedor 'custom' exige URL base")
        if self.api_key and self.credential_id:
            raise ValueError("informe api_key OU credential_id, não os dois")
        return self


class ProviderUpdate(BaseModel):
    display_name: str | None = Field(default=None, min_length=2, max_length=200)
    base_url: str | None = Field(default=None, max_length=500)
    api_key: str | None = Field(default=None, min_length=1, max_length=8000)
    """Rotação da chave. Nunca é devolvida."""
    credential_id: UUID | None = None
    priority: int | None = Field(default=None, ge=1, le=9999)
    config: dict[str, object] | None = None
    enabled: bool | None = None


class ProviderOut(ORMModel):
    id: UUID
    slug: str
    kind: str
    display_name: str
    base_url: str | None
    credential_id: UUID | None
    credential_slug: str | None = None
    capabilities: dict[str, object] = Field(default_factory=dict)
    config: dict[str, object] = Field(default_factory=dict)
    enabled: bool
    priority: int
    health_status: str | None
    health_detail: str | None
    health_checked_at: datetime | None
    credential_hint: str | None = None
    credential_backend: str | None = None
    model_count: int = 0
    enabled_model_count: int = 0
    chain_length: int = 0
    """Quantos modelos deste provedor estão na cadeia de fallback."""


class HealthCheckResult(BaseModel):
    status: Literal["ok", "down"]
    detail: str
    checked_at: datetime


class SyncResult(BaseModel):
    created: int
    updated: int
    total_in_catalog: int
    detail: str


class ProviderImpact(BaseModel):
    """Quem quebra se este provedor for desabilitado.

    Mostrar isso ANTES de confirmar é o que separa configuração global
    administrável de configuração global perigosa.
    """

    enabled_models: int
    agents_affected: int = 0
    agents_without_fallback: int = 0
    routines_affected: int = 0


# ─── Modelos ────────────────────────────────────────────────────────────────


class ModelOut(ORMModel):
    id: UUID
    provider_id: UUID
    provider_slug: str | None = None
    model_ref: str
    display_name: str
    family: str | None
    modality: str
    context_window: int | None
    max_output_tokens: int | None
    supports_tools: bool
    supports_vision: bool
    supports_streaming: bool
    price_in_per_mtok: float | None
    price_out_per_mtok: float | None
    embedding_dim: int | None
    enabled: bool
    is_default: bool
    fallback_order: int | None
    deprecated_at: datetime | None


class FallbackChainUpdate(BaseModel):
    """Define a cadeia do provedor: a ordem da lista é a ordem de tentativa.

    Modelos listados são habilitados e recebem posição 1..N. Modelos fora da
    lista saem da cadeia (mas continuam habilitados e escolhíveis a dedo).
    """

    model_ids: list[UUID] = Field(max_length=20)


class ChainStep(BaseModel):
    position: int
    provider_slug: str
    provider_priority: int
    model_id: UUID
    model_ref: str
    display_name: str
    fallback_order: int
    context_window: int | None
    supports_tools: bool
    price_in_per_mtok: float | None
    price_out_per_mtok: float | None
    usable: bool
    """Falso quando a credencial do provedor não resolve — o candidato existe
    na configuração mas seria pulado na execução."""
    blocked_reason: str | None = None


class ChainOut(BaseModel):
    steps: list[ChainStep]
    usable_steps: int


class ModelUpdate(BaseModel):
    display_name: str | None = Field(default=None, min_length=1, max_length=200)
    context_window: int | None = Field(default=None, ge=1)
    max_output_tokens: int | None = Field(default=None, ge=1)
    supports_tools: bool | None = None
    supports_vision: bool | None = None
    price_in_per_mtok: float | None = Field(default=None, ge=0)
    price_out_per_mtok: float | None = Field(default=None, ge=0)
    enabled: bool | None = None
    is_default: bool | None = None
    fallback_order: int | None = Field(default=None, ge=1, le=20)


# ─── Agentes ────────────────────────────────────────────────────────────────

URL_PATH_PATTERN = r"^[a-z0-9]+(?:[-/][a-z0-9]+)*$"


class AgentParams(BaseModel):
    """Parâmetros de inferência. Defaults conservadores por decisão: agente
    corporativo erra mais por criatividade excessiva que por falta dela."""

    model_config = ConfigDict(extra="forbid")

    temperature: float | None = Field(default=0.2, ge=0, le=2)
    top_p: float | None = Field(default=None, gt=0, le=1)
    max_tokens: int = Field(default=2048, ge=1, le=200_000)
    stop: list[str] = Field(default_factory=list, max_length=4)


class AgentLimits(BaseModel):
    """Os três tetos da ADR-0009. Sem opção de ilimitado, por desenho."""

    model_config = ConfigDict(extra="forbid")

    max_iterations: int = Field(default=8, ge=1, le=100)
    timeout_s: int = Field(default=60, ge=1, le=3600)
    max_cost_usd: float = Field(default=0.50, gt=0, le=1000)


class ToolBinding(BaseModel):
    tool: str
    """Nome da ferramenta nativa. Ferramentas de catálogo chegam na F3."""
    approval: Literal["auto", "human"] = "auto"


class MemoryBinding(BaseModel):
    memory_id: UUID
    mode: Literal["read", "read_write"] = "read"


class AgentVersionIn(BaseModel):
    system_prompt: str = Field(min_length=1, max_length=100_000)
    model_id: UUID
    fallback_model_ids: list[UUID] = Field(default_factory=list, max_length=5)
    params: AgentParams = Field(default_factory=AgentParams)
    limits: AgentLimits = Field(default_factory=AgentLimits)
    tool_bindings: list[ToolBinding] = Field(default_factory=list)
    memory_bindings: list[MemoryBinding] = Field(default_factory=list)
    output_schema: dict[str, object] | None = None
    changelog: str | None = Field(default=None, max_length=2000)


class AgentVersionOut(ORMModel):
    id: UUID
    version: int
    system_prompt: str
    model_id: UUID
    model_ref: str | None = None
    fallback_model_ids: list[UUID]
    params: dict[str, object]
    limits: dict[str, object]
    tool_bindings: list[dict[str, object]]
    memory_bindings: list[dict[str, object]]
    output_schema: dict[str, object] | None
    changelog: str | None
    created_at: datetime
    published_at: datetime | None
    tested_at: datetime | None


class AgentCreate(BaseModel):
    slug: str = Field(pattern=SLUG_PATTERN, min_length=2, max_length=100)
    name: str = Field(min_length=2, max_length=200)
    description: str = Field(min_length=10, max_length=2000)
    """Obrigatória e com mínimo real: aparece no catálogo e é o que um agente
    supervisor lê para decidir delegação."""
    url_path: str | None = Field(default=None, pattern=URL_PATH_PATTERN, max_length=100)
    """Caminho público. Omitido, usa o slug."""
    owner_team_id: UUID | None = None
    tags: list[str] = Field(default_factory=list, max_length=12)
    visibility: Literal["private", "team", "workspace"] = "workspace"
    version: AgentVersionIn


class AgentUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    description: str | None = Field(default=None, min_length=10, max_length=2000)
    owner_team_id: UUID | None = None
    tags: list[str] | None = Field(default=None, max_length=12)
    visibility: Literal["private", "team", "workspace"] | None = None


class AgentOut(ORMModel):
    id: UUID
    slug: str
    url_path: str
    name: str
    description: str
    owner_team_id: UUID | None
    owner_team_slug: str | None = None
    lifecycle: str
    tags: list[str]
    visibility: str
    current_version: int | None = None
    draft_version: int | None = None
    model_ref: str | None = None
    tool_count: int = 0
    created_at: datetime
    updated_at: datetime

    # Uso recente — o card do catálogo mostra o agente vivo, não só o
    # cadastro. Janela de 7 dias.
    runs_7d: int = 0
    cost_7d: Decimal | None = None
    """Nulo quando nenhum run teve custo conhecido; zero afirmaria gratuidade."""
    errors_7d: int = 0
    last_run_at: datetime | None = None
    last_run_status: str | None = None
    """Status da execução mais recente. O card mostra "Falha" quando a última
    não deu certo — saber que o agente está publicado não ajuda se ele acabou
    de quebrar."""

    runs_prev_7d: int = 0
    cost_prev_7d: Decimal | None = None
    """Janela de 7 dias anterior, para a variação. Um indicador com seta sem
    período de comparação é enfeite."""

    runs_series: list[int] = []
    """Execuções por dia nos últimos 7 dias, do mais antigo ao mais recente."""
    errors_series: list[int] = []


class VersionDiffOut(BaseModel):
    """O que mudou de uma versão para a anterior, campo a campo."""

    capabilities_added: list[str] = []
    capabilities_removed: list[str] = []
    capabilities_reworded: list[str] = []
    tools_added: list[str] = []
    tools_removed: list[str] = []
    model_from: str | None = None
    model_to: str | None = None
    fallbacks_changed: bool = False
    limits_changed: list[str] = []
    params_changed: list[str] = []
    prompt_delta_chars: int = 0
    prompt_changed: bool = False


class TimelineEntry(BaseModel):
    """Uma versão na linha do tempo do agente."""

    version: int
    created_at: datetime
    published_at: datetime | None = None
    is_current: bool = False
    changelog: str
    summary: str
    """Recalculado na leitura a partir do diff real, e não lido do banco: as
    versões criadas antes do diff existir têm changelog genérico gravado."""
    origin: Literal["pipeline", "manual"]
    capabilities: list[str] = []
    diff: VersionDiffOut
    model_ref: str | None = None
    tool_count: int = 0
    # Uso atribuído a esta versão — mostra se a versão nova foi de fato
    # exercitada antes de virar a corrente.
    runs: int = 0
    cost_usd: Decimal | None = None
    errors: int = 0


class InsightOut(BaseModel):
    """Um achado sobre a operação do agente, com a evidência que o sustenta."""

    kind: str
    severity: Literal["high", "medium", "low"]
    title: str
    detail: str
    evidence: list[str] = []
    suggestion: str = ""
    """Texto pronto para alimentar o pipeline de evolução. Vazio quando o
    problema não se resolve mudando o agente — fallback, por exemplo, é
    problema de provedor."""
    affected_runs: int = 0


class AgentInsights(BaseModel):
    agent_slug: str
    days: int
    runs: int
    insights: list[InsightOut]


class AgentTimeline(BaseModel):
    agent_slug: str
    agent_name: str
    entries: list[TimelineEntry]
    """Da mais recente para a mais antiga."""


class PublishRequest(BaseModel):
    version: int | None = None
    """Omitido, publica o rascunho corrente."""


class InvokeRequest(BaseModel):
    message: str = Field(min_length=1, max_length=100_000)
    version: int | None = None
    stream: bool = False


class InvokeResponse(BaseModel):
    run_id: UUID
    status: str
    text: str | None
    tokens_in: int
    tokens_out: int
    cost_usd: float | None
    """Nulo quando algum modelo usado não tem preço — nunca zero."""
    iterations: int
    duration_ms: int
    used_fallback: bool


# ─── Execuções ──────────────────────────────────────────────────────────────


class SpanOut(ORMModel):
    id: UUID
    parent_span_id: UUID | None
    kind: str
    name: str
    status: str
    sequence: int
    input: dict[str, object] | None
    output: dict[str, object] | None
    attributes: dict[str, object]
    tokens_in: int | None
    tokens_out: int | None
    cost_usd: float | None
    started_at: datetime
    ended_at: datetime | None
    duration_ms: int | None


class RunOut(ORMModel):
    id: UUID
    kind: str
    subject_kind: str
    subject_id: UUID
    subject_version: int | None
    subject_name: str | None = None
    trigger_source: str
    status: str
    input: dict[str, object] | None
    output: dict[str, object] | None
    error: dict[str, object] | None
    tokens_in: int
    tokens_out: int
    cost_usd: float | None
    iterations: int
    used_fallback: bool
    queued_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    duration_ms: int | None


class RunDetail(RunOut):
    spans: list[SpanOut] = Field(default_factory=list)


# ─── Pipeline de criação ────────────────────────────────────────────────────


class AgentCreationRequest(BaseModel):
    description: str = Field(
        min_length=15,
        max_length=4000,
        description="O que o agente deve fazer, em linguagem natural.",
    )
    max_cost_usd: float = Field(default=1.0, gt=0, le=20)
    """Teto do processo de criação, separado do teto do agente: são dezenas de
    chamadas de LLM (ADR-0028)."""
    preferences: dict[str, object] = Field(default_factory=dict)
    enhance_agent_id: UUID | None = None
    """Quando preenchido, o pipeline evolui este agente: grava uma versão
    nova nele em vez de criar outro agente, preservando as capacidades que
    ele já tem."""


class SimilarAgent(BaseModel):
    """Agente parecido com o que está sendo pedido."""

    id: UUID
    slug: str
    name: str
    description: str
    lifecycle: str
    similarity: float
    """0 a 1, por sobreposição de palavras ponderada pela raridade.

    É um sinal fraco nesta escala de catálogo — leia junto de
    `matched_terms`, que mostra em cima de quê a pontuação foi feita."""
    matched_terms: list[str] = []
    """As palavras compartilhadas que mais pesaram. Ver "cobol, mainframe" e
    ver "valor, total" distingue num relance o que a pontuação não
    distingue."""
    capabilities: list[str] = []
    model_ref: str | None = None


class PipelineAnswers(BaseModel):
    answers: dict[str, str] = Field(min_length=1)


class PipelineStepOut(ORMModel):
    name: str
    position: int
    status: str
    attempts: int
    artifact: dict[str, object] | None
    error: dict[str, object] | None
    tokens_in: int
    tokens_out: int
    cost_usd: float | None
    model_ref: str | None
    duration_ms: int | None


class PipelineOut(ORMModel):
    id: UUID
    description: str
    status: str
    current_step: str | None
    agent_id: UUID | None
    agent_slug: str | None = None
    url_path: str | None = None
    open_questions: list[dict[str, object]]
    error: dict[str, object] | None
    tokens_in: int
    tokens_out: int
    cost_usd: float | None
    max_cost_usd: float
    created_at: datetime
    finished_at: datetime | None
    steps: list[PipelineStepOut] = Field(default_factory=list)


class PipelineDetail(PipelineOut):
    blueprint: dict[str, object] | None = None
    specification: dict[str, object] | None = None


# ─── Chat ───────────────────────────────────────────────────────────────────


class ChatMessageOut(ORMModel):
    id: UUID
    seq: int
    role: str
    content: list[dict[str, object]]
    tokens_in: int | None
    tokens_out: int | None
    cost_usd: float | None
    model_ref: str | None
    used_fallback: bool
    created_at: datetime


class ConversationOut(ORMModel):
    id: UUID
    agent_id: UUID | None
    title: str | None
    channel: str
    last_activity_at: datetime | None
    created_at: datetime
    message_count: int = 0


class ConversationDetail(ConversationOut):
    messages: list[ChatMessageOut] = Field(default_factory=list)


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=100_000)
    conversation_id: UUID | None = None
    """Omitido, abre uma conversa nova."""


class PublicAgentOut(BaseModel):
    """O que a tela de chat precisa saber do agente — sem configuração."""

    slug: str
    url_path: str
    name: str
    description: str
    lifecycle: str
    tools: list[str] = Field(default_factory=list)
    model_ref: str | None = None


# ─── Monitoramento ──────────────────────────────────────────────────────────
#
# `cost_usd` é opcional em todos os agregados por uma razão só: nulo
# significa "não sei", e zero significa "foi de graça". Confundir os dois faz
# o painel subestimar o gasto exatamente quando alguém cadastra um modelo sem
# preço. Por isso cada agregado carrega também a contagem do que ficou sem
# custo apurado.


class Totals(BaseModel):
    runs: int
    cost_usd: Decimal | None
    runs_without_cost: int
    tokens_in: int
    tokens_out: int
    errors: int
    fallback_runs: int
    p50_ms: int | None
    p95_ms: int | None


class CostPoint(BaseModel):
    day: date
    runs: int
    cost_usd: Decimal | None
    errors: int


class AgentCost(BaseModel):
    agent_id: UUID
    slug: str
    name: str
    runs: int
    cost_usd: Decimal | None
    runs_without_cost: int
    errors: int
    avg_ms: int | None


class ModelCost(BaseModel):
    model_ref: str
    provider: str
    calls: int
    tokens_in: int
    tokens_out: int
    cost_usd: Decimal | None
    calls_without_cost: int
    errors: int


class TriggerCost(BaseModel):
    source: str
    runs: int
    cost_usd: Decimal | None


class MetricsOverview(BaseModel):
    window: str
    days: int
    since: datetime
    totals: Totals
    series: list[CostPoint]
    by_agent: list[AgentCost]
    by_model: list[ModelCost]
    by_trigger: list[TriggerCost]
