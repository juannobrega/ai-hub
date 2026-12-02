"""Schemas de entrada e saída da API v1."""

from datetime import datetime
from typing import Annotated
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
