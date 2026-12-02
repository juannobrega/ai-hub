"""Modelos da fase F0: identidade, times e credenciais.

Segue docs/planning/02-arquitetura/modelo-de-dados.md. Toda entidade de
catálogo carrega `workspace_id` desde a primeira migração (ADR-0017), mesmo
com um único workspace na v1.
"""

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import INET, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ai_hub.db.base import Base, TimestampMixin
from ai_hub.domain.ids import uuid7


class Workspace(Base, TimestampMixin):
    __tablename__ = "workspaces"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid7)
    slug: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    settings: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False, server_default="{}")

    teams: Mapped[list["Team"]] = relationship(back_populates="workspace")


class Team(Base, TimestampMixin):
    __tablename__ = "teams"
    __table_args__ = (UniqueConstraint("workspace_id", "slug"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid7)
    workspace_id: Mapped[UUID] = mapped_column(
        ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False
    )
    slug: Mapped[str] = mapped_column(String(100), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    contact_email: Mapped[str | None] = mapped_column(String(320))
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    workspace: Mapped[Workspace] = relationship(back_populates="teams")
    memberships: Mapped[list["Membership"]] = relationship(
        back_populates="team", cascade="all, delete-orphan"
    )


class User(Base, TimestampMixin):
    __tablename__ = "users"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid7)
    email: Mapped[str] = mapped_column(String(320), unique=True, nullable=False)
    display_name: Mapped[str] = mapped_column(String(200), nullable=False)
    avatar_url: Mapped[str | None] = mapped_column(Text)
    # Nulo quando o usuário vem de OIDC (F1): só o login local tem hash.
    password_hash: Mapped[str | None] = mapped_column(Text)
    # Papel global; o papel por time fica em Membership (ver doc 10).
    role: Mapped[str] = mapped_column(String(20), nullable=False, server_default="viewer")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true")
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    memberships: Mapped[list["Membership"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )


class Membership(Base):
    __tablename__ = "memberships"

    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    team_id: Mapped[UUID] = mapped_column(
        ForeignKey("teams.id", ondelete="CASCADE"), primary_key=True
    )
    role: Mapped[str] = mapped_column(String(20), nullable=False, server_default="member")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    user: Mapped[User] = relationship(back_populates="memberships")
    team: Mapped[Team] = relationship(back_populates="memberships")


class Credential(Base, TimestampMixin):
    """Segredo usado pelo Hub.

    Dois modos (ADR-0025):

    - `backend="db"`: o valor foi digitado na interface e está aqui, **cifrado**
      com AES-GCM por uma chave derivada de `APP_SECRET_KEY` — que não vive no
      banco. É o caminho padrão, e o único que dispensa acesso ao servidor.
    - `backend="env"|"vault"|...`: só a referência fica aqui; o valor vem de
      fora. Continua disponível para quem preferir cofre externo.

    Em nenhum dos dois a API devolve o valor. O que a interface mostra é
    `hint`, suficiente para confirmar *qual* chave foi configurada.
    """

    __tablename__ = "credentials"
    __table_args__ = (UniqueConstraint("workspace_id", "slug"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid7)
    workspace_id: Mapped[UUID] = mapped_column(
        ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False
    )
    slug: Mapped[str] = mapped_column(String(100), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    backend: Mapped[str] = mapped_column(String(20), nullable=False, server_default="db")
    ref: Mapped[str | None] = mapped_column(Text)
    """Referência externa. Nulo quando `backend="db"`."""
    secret_ciphertext: Mapped[bytes | None] = mapped_column(LargeBinary)
    secret_nonce: Mapped[bytes | None] = mapped_column(LargeBinary)
    key_id: Mapped[str | None] = mapped_column(String(32))
    """Impressão digital da chave que cifrou. Detecta APP_SECRET_KEY trocada."""
    hint: Mapped[str | None] = mapped_column(String(40))
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Provider(Base, TimestampMixin):
    """Fornecedor de inferência, global ao workspace (ADR-0011).

    Agentes e ferramentas consomem provedores; não os configuram. Criar ou
    editar um agente nunca envolve credencial: envolve escolher um modelo de um
    catálogo já habilitado.
    """

    __tablename__ = "providers"
    __table_args__ = (UniqueConstraint("workspace_id", "slug"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid7)
    workspace_id: Mapped[UUID] = mapped_column(
        ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False
    )
    slug: Mapped[str] = mapped_column(String(100), nullable=False)
    kind: Mapped[str] = mapped_column(String(30), nullable=False)
    """anthropic | openai_compatible | voyage | local"""
    display_name: Mapped[str] = mapped_column(String(200), nullable=False)
    base_url: Mapped[str | None] = mapped_column(Text)
    credential_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("credentials.id", ondelete="SET NULL")
    )
    capabilities: Mapped[dict[str, object]] = mapped_column(
        JSONB, nullable=False, server_default="{}"
    )
    config: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False, server_default="{}")
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true")
    priority: Mapped[int] = mapped_column(Integer, nullable=False, server_default="100")
    """Ordem de tentativa entre provedores: menor número tenta primeiro.

    Combinada com `models.fallback_order`, forma a cadeia global — esgotados os
    modelos de um provedor, a execução passa ao provedor seguinte."""
    health_status: Mapped[str | None] = mapped_column(String(20))
    """ok | degraded | down | None (nunca testado)"""
    health_detail: Mapped[str | None] = mapped_column(Text)
    health_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    credential: Mapped["Credential | None"] = relationship(lazy="selectin")
    models: Mapped[list["Model"]] = relationship(
        back_populates="provider", cascade="all, delete-orphan"
    )


class Model(Base, TimestampMixin):
    """Modelo oferecido por um provedor.

    Preço nulo é significativo: aparece como "—" na UI e no trace, nunca como
    zero. Zero mentiria no dashboard de custo.
    """

    __tablename__ = "models"
    __table_args__ = (
        UniqueConstraint("provider_id", "model_ref"),
        Index("ix_models_enabled", "provider_id", "enabled"),
        Index("ix_models_fallback", "provider_id", "fallback_order"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid7)
    provider_id: Mapped[UUID] = mapped_column(
        ForeignKey("providers.id", ondelete="CASCADE"), nullable=False
    )
    model_ref: Mapped[str] = mapped_column(String(200), nullable=False)
    """Identificador no provedor: "claude-opus-5", "anthropic/claude-opus-5"."""
    display_name: Mapped[str] = mapped_column(String(200), nullable=False)
    family: Mapped[str | None] = mapped_column(String(50))
    modality: Mapped[str] = mapped_column(String(20), nullable=False, server_default="chat")
    context_window: Mapped[int | None] = mapped_column(Integer)
    max_output_tokens: Mapped[int | None] = mapped_column(Integer)
    supports_tools: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    supports_vision: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    supports_streaming: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true")
    price_in_per_mtok: Mapped[Decimal | None] = mapped_column(Numeric(12, 4))
    price_out_per_mtok: Mapped[Decimal | None] = mapped_column(Numeric(12, 4))
    embedding_dim: Mapped[int | None] = mapped_column(Integer)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    """Falso por padrão: modelo sincronizado do provedor precisa ser revisado
    antes de alguém poder usá-lo em produção."""
    is_default: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    fallback_order: Mapped[int | None] = mapped_column(Integer)
    """Posição na cadeia de fallback do provedor: 1 tenta primeiro.

    Nulo significa "fora da cadeia": o modelo pode ser escolhido explicitamente
    por um agente, mas não entra na sequência automática."""
    deprecated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    metadata_: Mapped[dict[str, object]] = mapped_column(
        "metadata", JSONB, nullable=False, server_default="{}"
    )

    provider: Mapped[Provider] = relationship(back_populates="models", lazy="selectin")


class ApiKey(Base, TimestampMixin):
    """Chave de API. Guardamos o hash e um prefixo visível para identificação."""

    __tablename__ = "api_keys"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid7)
    workspace_id: Mapped[UUID] = mapped_column(
        ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    prefix: Mapped[str] = mapped_column(String(24), unique=True, nullable=False)
    key_hash: Mapped[str] = mapped_column(Text, nullable=False)
    scopes: Mapped[list[str]] = mapped_column(JSONB, nullable=False, server_default="[]")
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AuditLog(Base):
    """Append-only: a role da aplicação não recebe UPDATE nem DELETE aqui."""

    __tablename__ = "audit_log"
    __table_args__ = (
        Index("ix_audit_log_resource", "resource_kind", "resource_id", "at"),
        Index("ix_audit_log_workspace_at", "workspace_id", "at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    workspace_id: Mapped[UUID] = mapped_column(nullable=False)
    actor_kind: Mapped[str] = mapped_column(String(20), nullable=False)
    actor_id: Mapped[UUID | None] = mapped_column()
    action: Mapped[str] = mapped_column(String(100), nullable=False)
    resource_kind: Mapped[str] = mapped_column(String(50), nullable=False)
    resource_id: Mapped[UUID | None] = mapped_column()
    before: Mapped[dict[str, object] | None] = mapped_column(JSONB)
    after: Mapped[dict[str, object] | None] = mapped_column(JSONB)
    ip: Mapped[str | None] = mapped_column(INET)
    user_agent: Mapped[str | None] = mapped_column(Text)
    at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
