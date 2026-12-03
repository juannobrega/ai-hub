"""Modelos da fase F0: identidade, times e credenciais.

Segue docs/planning/02-arquitetura/modelo-de-dados.md. Toda entidade de
catálogo carrega `workspace_id` desde a primeira migração (ADR-0017), mesmo
com um único workspace na v1.
"""

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import (
    ARRAY,
    BigInteger,
    Boolean,
    CheckConstraint,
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
    text,
)
from sqlalchemy.dialects.postgresql import INET, JSONB
from sqlalchemy.dialects.postgresql import UUID as PGUUID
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


class Agent(Base, TimestampMixin):
    """Agente — a entidade central do Hub.

    Segue a anatomia definida pelo dono do produto
    (docs/planning/01-produto/anatomia-do-agente.md):

        url path  → como o mundo fora do Hub fala com ele
        shared    → ferramentas e memórias do catálogo, vinculadas
        própria   → a memória que nasce e morre com o agente
        models    → primário + cadeia de fallback

    A configuração vive em `agent_versions`, que é imutável. Esta tabela
    guarda só a identidade e o ponteiro para a versão publicada.
    """

    __tablename__ = "agents"
    __table_args__ = (
        UniqueConstraint("workspace_id", "slug"),
        # O caminho é contrato publicado: dois agentes não podem disputá-lo.
        UniqueConstraint("workspace_id", "url_path"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid7)
    workspace_id: Mapped[UUID] = mapped_column(
        ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False
    )
    slug: Mapped[str] = mapped_column(String(100), nullable=False)
    """Organiza o catálogo. Pode ser renomeado."""
    url_path: Mapped[str] = mapped_column(String(100), nullable=False)
    """Caminho público em /a/{url_path}. É contrato: não muda depois de
    publicado, porque quem integrou não pode quebrar por causa de um nome
    melhor."""
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    """Obrigatória: aparece no catálogo e é o que um supervisor lê para
    decidir delegação. Descrição vazia degrada a orquestração."""
    owner_team_id: Mapped[UUID | None] = mapped_column(ForeignKey("teams.id", ondelete="SET NULL"))
    lifecycle: Mapped[str] = mapped_column(String(20), nullable=False, server_default="draft")
    """draft | published | deprecated"""
    current_version_id: Mapped[UUID | None] = mapped_column()
    """Versão publicada. FK adicionada depois de agent_versions existir."""
    draft_version_id: Mapped[UUID | None] = mapped_column()
    """Versão em edição, ainda não publicada."""
    tags: Mapped[list[str]] = mapped_column(ARRAY(String), nullable=False, server_default="{}")
    visibility: Mapped[str] = mapped_column(String(20), nullable=False, server_default="workspace")
    created_by: Mapped[UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    versions: Mapped[list["AgentVersion"]] = relationship(
        back_populates="agent",
        cascade="all, delete-orphan",
        foreign_keys="AgentVersion.agent_id",
    )


class AgentVersion(Base):
    """Snapshot imutável da configuração (ADR-0005).

    Nada aqui muda depois de criado. Editar um agente cria uma versão nova;
    publicar move o ponteiro. É o que permite reproduzir um run antigo,
    comparar duas configurações e avaliar por versão.
    """

    __tablename__ = "agent_versions"
    __table_args__ = (UniqueConstraint("agent_id", "version"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid7)
    agent_id: Mapped[UUID] = mapped_column(
        ForeignKey("agents.id", ondelete="CASCADE"), nullable=False
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    system_prompt: Mapped[str] = mapped_column(Text, nullable=False)

    # ─── Models (a base da anatomia) ────────────────────────────────────────
    model_id: Mapped[UUID] = mapped_column(ForeignKey("models.id"), nullable=False)
    fallback_model_ids: Mapped[list[UUID]] = mapped_column(
        ARRAY(PGUUID(as_uuid=True)), nullable=False, server_default="{}"
    )
    """Fallbacks próprios do agente, em ordem. Têm precedência sobre a cadeia
    global dos provedores, que serve de rede de segurança a partir dali."""

    params: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False, server_default="{}")
    """temperature, top_p, stop, max_tokens"""
    limits: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False, server_default="{}")
    """max_iterations, timeout_s, max_cost_usd — sem opção de ilimitado
    (ADR-0009)."""

    # ─── Componentes compartilhados e próprios ──────────────────────────────
    tool_bindings: Mapped[list[dict[str, object]]] = mapped_column(
        JSONB, nullable=False, server_default="[]"
    )
    kb_bindings: Mapped[list[dict[str, object]]] = mapped_column(
        JSONB, nullable=False, server_default="[]"
    )
    memory_bindings: Mapped[list[dict[str, object]]] = mapped_column(
        JSONB, nullable=False, server_default="[]"
    )
    """[{memory_id, mode: "read" | "read_write"}] — o modo é explícito porque
    memória compartilhada sem controle de escrita vira canal de contaminação
    entre agentes que não deveriam se influenciar."""

    guardrails: Mapped[dict[str, object]] = mapped_column(
        JSONB, nullable=False, server_default="{}"
    )
    output_schema: Mapped[dict[str, object] | None] = mapped_column(JSONB)

    specification: Mapped[dict[str, object] | None] = mapped_column(JSONB)
    """Contrato entre o pipeline e o runtime (ADR-0028), validável por JSON
    Schema e versionado em `schema_version`. As colunas acima guardam o que
    precisa de chave estrangeira e índice; o resto vive aqui."""
    blueprint: Mapped[dict[str, object] | None] = mapped_column(JSONB)
    """O projeto que originou esta versão, quando veio do pipeline. Permite
    auditar *por que* a configuração ficou assim."""
    pipeline_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("agent_pipelines.id", ondelete="SET NULL")
    )

    changelog: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    tested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    """Quando foi executada no playground. Publicar exige ter sido testada ao
    menos uma vez (ADR-0012)."""

    agent: Mapped[Agent] = relationship(back_populates="versions", foreign_keys=[agent_id])
    model: Mapped[Model] = relationship(lazy="selectin")


class AgentPipeline(Base, TimestampMixin):
    """Uma execução do pipeline de criação (ADR-0028).

    O estado vive aqui e nas etapas, não em memória do processo: criar um
    agente envolve dezenas de chamadas de LLM, e um reinício no meio não pode
    obrigar a recomeçar da análise de intenção.
    """

    __tablename__ = "agent_pipelines"
    __table_args__ = (Index("ix_pipelines_status", "workspace_id", "status", "created_at"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid7)
    workspace_id: Mapped[UUID] = mapped_column(
        ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False
    )
    description: Mapped[str] = mapped_column(Text, nullable=False)
    """A descrição em linguagem natural, como a pessoa escreveu. Preservada
    porque é a intenção original, e toda etapa seguinte é interpretação."""
    preferences: Mapped[dict[str, object]] = mapped_column(
        JSONB, nullable=False, server_default="{}"
    )
    status: Mapped[str] = mapped_column(String(24), nullable=False, server_default="queued")
    """queued | running | awaiting_input | awaiting_approval | succeeded
    | failed | cancelled"""
    current_step: Mapped[str | None] = mapped_column(String(40))

    agent_id: Mapped[UUID | None] = mapped_column(ForeignKey("agents.id", ondelete="SET NULL"))
    """Preenchido na publicação. Nulo enquanto o agente não existe."""
    blueprint: Mapped[dict[str, object] | None] = mapped_column(JSONB)
    specification: Mapped[dict[str, object] | None] = mapped_column(JSONB)

    open_questions: Mapped[list[dict[str, object]]] = mapped_column(
        JSONB, nullable=False, server_default="[]"
    )
    """Lacunas que exigem resposta. Só entram aqui as que mudam comportamento
    ou segurança — o resto vira pressuposto explícito."""
    answers: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False, server_default="{}")

    error: Mapped[dict[str, object] | None] = mapped_column(JSONB)

    job_id: Mapped[str | None] = mapped_column(String(64))
    """Trabalho enfileirado que executa este pipeline."""
    heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    """Atualizado pelo worker a cada etapa. É o que distingue "rodando" de
    "morreu rodando": sem ele, um pipeline travado é indistinguível de um
    lento, e nenhum dos dois pode ser retomado com segurança."""

    tokens_in: Mapped[int] = mapped_column(BigInteger, nullable=False, server_default="0")
    tokens_out: Mapped[int] = mapped_column(BigInteger, nullable=False, server_default="0")
    cost_usd: Mapped[Decimal | None] = mapped_column(Numeric(12, 6))
    max_cost_usd: Mapped[Decimal] = mapped_column(
        Numeric(12, 6), nullable=False, server_default="1.00"
    )
    """Teto do pipeline, separado do teto do agente: são vinte a cinquenta
    chamadas de LLM, e um loop de otimização é um loop caro."""

    created_by: Mapped[UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    steps: Mapped[list["PipelineStep"]] = relationship(
        back_populates="pipeline", cascade="all, delete-orphan", order_by="PipelineStep.position"
    )


class PipelineStep(Base):
    """Estado de uma etapa. O resultado fica no `artifact`.

    Etapa concluída tem o artefato persistido: falha na avaliação não obriga a
    repetir a análise de intenção.
    """

    __tablename__ = "pipeline_steps"
    __table_args__ = (UniqueConstraint("pipeline_id", "name"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid7)
    pipeline_id: Mapped[UUID] = mapped_column(
        ForeignKey("agent_pipelines.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(40), nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default="pending")
    """pending | running | completed | failed | skipped | awaiting_input"""
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")

    artifact: Mapped[dict[str, object] | None] = mapped_column(JSONB)
    error: Mapped[dict[str, object] | None] = mapped_column(JSONB)
    tokens_in: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    tokens_out: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    cost_usd: Mapped[Decimal | None] = mapped_column(Numeric(12, 6))
    model_ref: Mapped[str | None] = mapped_column(String(200))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    duration_ms: Mapped[int | None] = mapped_column(Integer)

    pipeline: Mapped[AgentPipeline] = relationship(back_populates="steps")


class Conversation(Base, TimestampMixin):
    """Conversa com um agente (ADR-0029).

    Persistida porque recarregar a página não pode apagar o contexto — é o
    primeiro reflexo de quem está testando um agente.
    """

    __tablename__ = "conversations"
    __table_args__ = (Index("ix_conversations_agente", "agent_id", "last_activity_at"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid7)
    workspace_id: Mapped[UUID] = mapped_column(
        ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False
    )
    agent_id: Mapped[UUID | None] = mapped_column(ForeignKey("agents.id", ondelete="CASCADE"))
    title: Mapped[str | None] = mapped_column(String(200))
    channel: Mapped[str] = mapped_column(String(20), nullable=False, server_default="chat")
    """chat | playground | api"""
    created_by: Mapped[UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    last_activity_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    messages: Mapped[list["ChatMessage"]] = relationship(
        back_populates="conversation", cascade="all, delete-orphan", order_by="ChatMessage.seq"
    )


class ChatMessage(Base):
    """Mensagem de uma conversa.

    Guarda blocos (texto, uso de ferramenta, resultado) em vez de só texto,
    para que a interface possa mostrar o que o agente fez, e não apenas o que
    ele disse.
    """

    __tablename__ = "messages"
    __table_args__ = (UniqueConstraint("conversation_id", "seq"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid7)
    conversation_id: Mapped[UUID] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False
    )
    run_id: Mapped[UUID | None] = mapped_column(ForeignKey("runs.id", ondelete="SET NULL"))
    seq: Mapped[int] = mapped_column(Integer, nullable=False)
    role: Mapped[str] = mapped_column(String(16), nullable=False)
    """user | assistant"""
    content: Mapped[list[dict[str, object]]] = mapped_column(
        JSONB, nullable=False, server_default="[]"
    )
    tokens_in: Mapped[int | None] = mapped_column(Integer)
    tokens_out: Mapped[int | None] = mapped_column(Integer)
    cost_usd: Mapped[Decimal | None] = mapped_column(Numeric(12, 6))
    model_ref: Mapped[str | None] = mapped_column(String(200))
    used_fallback: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    conversation: Mapped[Conversation] = relationship(back_populates="messages")


class Memory(Base, TimestampMixin):
    """Memória, nos dois escopos da anatomia.

    `shared`: registrada no Hub e vinculável a vários agentes — serve ao caso
    em que dois agentes precisam enxergar o mesmo estado sem copiar contexto
    entre eles (ADR-0008).

    `agent`: nasce e morre com o agente, e não é visível a mais ninguém. É o
    default — um agente começa privado e só ganha acesso ao compartilhado
    quando alguém decide vinculá-lo.
    """

    __tablename__ = "memories"
    __table_args__ = (
        UniqueConstraint("workspace_id", "slug"),
        # O banco garante a regra: memória de agente tem dono, compartilhada não.
        CheckConstraint(
            "(scope = 'agent') = (owner_agent_id IS NOT NULL)",
            name="scope_implica_dono",
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid7)
    workspace_id: Mapped[UUID] = mapped_column(
        ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False
    )
    slug: Mapped[str] = mapped_column(String(100), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    scope: Mapped[str] = mapped_column(String(10), nullable=False)
    """shared | agent"""
    owner_agent_id: Mapped[UUID | None] = mapped_column(ForeignKey("agents.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    """conversation | summary | key_value | vector"""
    config: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False, server_default="{}")
    retention: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False, server_default="{}")
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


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


class Run(Base):
    """Uma execução concreta.

    Agrega o que aconteceu: entrada, saída, status, tokens e custo. O detalhe
    de *como* aconteceu vive nos spans.
    """

    __tablename__ = "runs"
    __table_args__ = (
        UniqueConstraint("workspace_id", "idempotency_key"),
        Index("ix_runs_subject", "subject_kind", "subject_id", "queued_at"),
        Index(
            "ix_runs_ativos",
            "status",
            postgresql_where=text("status in ('queued','running','awaiting_approval')"),
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid7)
    workspace_id: Mapped[UUID] = mapped_column(
        ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False
    )
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    """agent | workflow | routine | ingestion | eval"""
    subject_kind: Mapped[str] = mapped_column(String(20), nullable=False)
    subject_id: Mapped[UUID] = mapped_column(nullable=False)
    subject_version: Mapped[int | None] = mapped_column(Integer)
    parent_run_id: Mapped[UUID | None] = mapped_column(ForeignKey("runs.id", ondelete="SET NULL"))
    conversation_id: Mapped[UUID | None] = mapped_column()
    trigger_source: Mapped[str] = mapped_column(String(20), nullable=False)
    """ui | api | cron | webhook | event | agent | playground"""
    idempotency_key: Mapped[str | None] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(20), nullable=False)

    input: Mapped[dict[str, object] | None] = mapped_column(JSONB)
    output: Mapped[dict[str, object] | None] = mapped_column(JSONB)
    error: Mapped[dict[str, object] | None] = mapped_column(JSONB)

    tokens_in: Mapped[int] = mapped_column(BigInteger, nullable=False, server_default="0")
    tokens_out: Mapped[int] = mapped_column(BigInteger, nullable=False, server_default="0")
    cost_usd: Mapped[Decimal | None] = mapped_column(Numeric(12, 6))
    """Nulo quando algum modelo usado não tem preço configurado. Zero
    afirmaria que foi de graça (ver nota em Model.price_in_per_mtok)."""
    iterations: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    used_fallback: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    """Destacado fora dos spans: fallback que ninguém nota é provedor primário
    fora do ar por uma semana sem ninguém perceber."""

    actor_user_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    queued_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    duration_ms: Mapped[int | None] = mapped_column(Integer)

    spans: Mapped[list["Span"]] = relationship(back_populates="run", cascade="all, delete-orphan")


class Span(Base):
    """Unidade dentro de um run: uma chamada de LLM, uma ferramenta, um
    retrieval, uma tentativa de fallback.

    É o que permite responder "o que aconteceu?" sem abrir o banco — e é tela
    de produto, não telemetria (ADR-0006).
    """

    __tablename__ = "spans"
    __table_args__ = (Index("ix_spans_run", "run_id", "started_at"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid7)
    run_id: Mapped[UUID] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"), nullable=False)
    parent_span_id: Mapped[UUID | None] = mapped_column(ForeignKey("spans.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    """llm | tool | retrieval | guardrail | agent | memory"""
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    status: Mapped[str] = mapped_column(String(10), nullable=False)
    """ok | error | skipped"""
    sequence: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")

    input: Mapped[dict[str, object] | None] = mapped_column(JSONB)
    output: Mapped[dict[str, object] | None] = mapped_column(JSONB)
    attributes: Mapped[dict[str, object]] = mapped_column(
        JSONB, nullable=False, server_default="{}"
    )
    """Por tipo: llm → provider, model, finish_reason, tentativa, fallback_de;
    tool → tool_slug, http_status; retrieval → kb_ids, k, scores."""

    tokens_in: Mapped[int | None] = mapped_column(Integer)
    tokens_out: Mapped[int | None] = mapped_column(Integer)
    cost_usd: Mapped[Decimal | None] = mapped_column(Numeric(12, 6))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    duration_ms: Mapped[int | None] = mapped_column(Integer)

    run: Mapped[Run] = relationship(back_populates="spans")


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
