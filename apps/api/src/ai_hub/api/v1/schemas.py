"""Schemas de entrada e saída da API v1."""

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AfterValidator, BaseModel, ConfigDict, EmailStr, Field, field_validator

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
    slug: str = Field(pattern=SLUG_PATTERN, min_length=2, max_length=100)
    name: str = Field(min_length=2, max_length=200)
    kind: Literal["api_key", "bearer", "basic", "header", "oauth2"] = "api_key"
    backend: Literal["env", "vault", "aws_sm", "gcp_sm"] = "env"
    ref: str = Field(min_length=1, max_length=500)
    """Onde o valor está: nome da variável de ambiente, caminho no cofre, etc."""


class CredentialOut(ORMModel):
    id: UUID
    slug: str
    name: str
    kind: str
    backend: str
    ref: str
    last_used_at: datetime | None
    resolvable: bool = False
    """Se o valor pode ser lido agora. Falso aponta variável ausente ou vazia
    antes de alguém descobrir isso numa chamada de produção."""
    used_by_providers: int = 0


# ─── Provedores ─────────────────────────────────────────────────────────────


class ProviderCreate(BaseModel):
    slug: str = Field(pattern=SLUG_PATTERN, min_length=2, max_length=100)
    kind: Literal["anthropic", "openrouter", "openai_compatible"]
    display_name: str = Field(min_length=2, max_length=200)
    base_url: str | None = Field(default=None, max_length=500)
    credential_id: UUID | None = None
    config: dict[str, object] = Field(default_factory=dict)
    enabled: bool = True


class ProviderUpdate(BaseModel):
    display_name: str | None = Field(default=None, min_length=2, max_length=200)
    base_url: str | None = Field(default=None, max_length=500)
    credential_id: UUID | None = None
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
    health_status: str | None
    health_detail: str | None
    health_checked_at: datetime | None
    model_count: int = 0
    enabled_model_count: int = 0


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
    deprecated_at: datetime | None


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
