"""Schemas de entrada e saída da API v1."""

from datetime import datetime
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


ProviderKind = Literal["anthropic", "openrouter", "custom"]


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
