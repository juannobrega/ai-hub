"""Contratos das etapas do pipeline.

Cada etapa tem entrada e saída tipadas. Isso não é formalidade: os artefatos
são persistidos e lidos por etapas seguintes, possivelmente depois de um
reinício, e um dicionário solto é onde a incompatibilidade se esconde até a
publicação.

Os schemas também são o que vai ao modelo como `response_schema`, então o
nome e a descrição de cada campo são instrução — não documentação.
"""

from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class StepName(StrEnum):
    INTENT = "intent_analysis"
    FEASIBILITY = "feasibility_check"
    REQUIREMENTS = "requirements_engineering"
    ARCHITECTURE = "architecture_design"
    DISCOVERY = "resource_discovery"
    CONFIGURATION = "configuration_generation"
    VALIDATION = "validation_security"
    EVALUATION = "simulation_evaluation"
    OPTIMIZATION = "optimization"
    DEPLOYMENT = "deployment"


STEP_ORDER: tuple[StepName, ...] = (
    StepName.INTENT,
    StepName.FEASIBILITY,
    StepName.REQUIREMENTS,
    StepName.ARCHITECTURE,
    StepName.DISCOVERY,
    StepName.CONFIGURATION,
    StepName.VALIDATION,
    StepName.EVALUATION,
    StepName.OPTIMIZATION,
    StepName.DEPLOYMENT,
)

STEP_LABELS: dict[StepName, str] = {
    StepName.INTENT: "Entendendo o que você quer",
    StepName.FEASIBILITY: "Conferindo se dá para atender",
    StepName.REQUIREMENTS: "Levantando requisitos",
    StepName.ARCHITECTURE: "Projetando o agente",
    StepName.DISCOVERY: "Procurando os recursos necessários",
    StepName.CONFIGURATION: "Gerando a configuração",
    StepName.VALIDATION: "Validando",
    StepName.EVALUATION: "Testando o comportamento",
    StepName.OPTIMIZATION: "Ajustando",
    StepName.DEPLOYMENT: "Publicando",
}


class Artifact(BaseModel):
    """Base dos artefatos: nada de campo extra vindo do modelo."""

    model_config = ConfigDict(extra="forbid")


# ─── 1. Intent Analysis ─────────────────────────────────────────────────────


class Capabilities(Artifact):
    document_processing: bool = Field(description="Precisa ler ou extrair conteúdo de arquivos.")
    knowledge_retrieval: bool = Field(
        description="Precisa consultar uma base de documentos da empresa."
    )
    external_tools: bool = Field(description="Precisa chamar sistemas externos ou fazer cálculos.")
    long_term_memory: bool = Field(
        description="Precisa lembrar de informações entre conversas diferentes."
    )


class IntentArtifact(Artifact):
    agent_type: str = Field(
        description="Categoria em snake_case, ex.: document_analysis, travel_planning."
    )
    domain: str = Field(description="Domínio de atuação, ex.: legal, viagens, suporte.")
    objective: str = Field(description="Objetivo principal, em uma frase.")
    description: str = Field(
        description="Descrição do agente para o catálogo, em uma ou duas frases."
    )
    suggested_name: str = Field(description="Nome curto e legível para o agente.")
    inputs: list[str] = Field(description="Tipos de entrada: text, file, url, image.")
    outputs: list[str] = Field(
        description="Resultados esperados, ex.: structured_report, answer, classification."
    )
    capabilities: Capabilities
    complexity: Literal["low", "medium", "high"]
    required_capabilities: list[str] = Field(
        default_factory=list,
        description=(
            "O que o agente PRECISA conseguir fazer para atender o pedido, "
            "escolhido do vocabulário fornecido. Só o que é essencial: se o "
            "agente apenas fala sobre um assunto, isso não exige a capacidade "
            "correspondente."
        ),
    )


# ─── 1-A. Feasibility ───────────────────────────────────────────────────────


class CapabilityCheck(Artifact):
    capability: str
    label: str
    availability: Literal["available", "partial", "planned", "unavailable"]
    reason: str = ""
    alternative: str = ""
    phase: str = ""


class FeasibilityArtifact(Artifact):
    """O que o pedido exige, contra o que a plataforma faz hoje."""

    feasible: bool
    checked: list[CapabilityCheck]
    blocking: list[CapabilityCheck] = Field(
        default_factory=list, description="O que impede o agente de existir de forma honesta."
    )
    unknown: list[str] = Field(
        default_factory=list,
        description="Capacidades citadas fora do vocabulário — ignoradas, mas registradas.",
    )
    summary: str


# ─── 2. Requirements Engineering ────────────────────────────────────────────


class Assumption(Artifact):
    name: str
    value: str
    rationale: str = Field(description="Por que esse pressuposto é razoável.")
    confidence: float = Field(ge=0, le=1)


class OpenQuestion(Artifact):
    id: str = Field(description="Identificador curto em snake_case.")
    question: str
    why: str = Field(description="O que muda na resposta conforme a escolha.")
    priority: Literal["critical", "important", "optional"]
    options: list[str] = Field(default_factory=list, description="Alternativas, quando houver.")


class NonFunctional(Artifact):
    response_format: Literal["text", "markdown", "json"] = "markdown"
    max_execution_time_s: int = Field(ge=5, le=600)
    security_level: Literal["low", "standard", "high"] = "standard"


class RequirementsArtifact(Artifact):
    functional: list[str] = Field(description="O que o agente precisa saber fazer.")
    non_functional: NonFunctional
    constraints: list[str] = Field(
        description="Restrições de comportamento, ex.: não inventar referências."
    )
    assumptions: list[Assumption]
    open_questions: list[OpenQuestion]


# ─── 3. Architecture Design ─────────────────────────────────────────────────


class MemoryPlan(Artifact):
    enabled: bool
    type: Literal["none", "conversation", "persistent", "semantic"] = "none"
    rationale: str


class KnowledgePlan(Artifact):
    required: bool
    strategy: Literal["none", "rag", "attached_documents"] = "none"
    rationale: str


class ModelPlan(Artifact):
    capability_needs: list[
        Literal["tools", "vision", "long_context", "reasoning", "low_cost", "low_latency"]
    ] = Field(description="Capacidades que o modelo precisa ter.")
    quality_tier: Literal["economy", "balanced", "premium"] = Field(
        default="balanced",
        description=(
            "Faixa de capacidade exigida. 'economy' para classificar, extrair ou "
            "rotear; 'balanced' para a maioria dos agentes de atendimento e "
            "análise; 'premium' só quando a tarefa exige raciocínio difícil, "
            "porque custa de cinco a cinquenta vezes mais por chamada."
        ),
    )
    rationale: str


class ArchitectureArtifact(Artifact):
    # Só single_agent por enquanto: multiagente depende de workflows (ADR-0030).
    pattern: Literal["single_agent"] = "single_agent"
    model: ModelPlan
    memory: MemoryPlan
    knowledge: KnowledgePlan
    tools_needed: list[str] = Field(
        description="Capacidades de ferramenta necessárias, descritas por função "
        "e não por nome de produto. Ex.: 'saber a data atual', 'fazer contas'."
    )
    output_format: Literal["text", "markdown", "json"]
    max_iterations: int = Field(ge=1, le=20)
    rationale: str = Field(description="Por que esta é a arquitetura mais simples que atende.")


# ─── 4. Resource Discovery ──────────────────────────────────────────────────


class ResolvedTool(Artifact):
    name: str
    reason: str


class MissingResource(Artifact):
    type: Literal["knowledge_base", "tool", "integration"]
    need: str
    reason: str


class DiscoveryArtifact(Artifact):
    tools: list[ResolvedTool]
    missing: list[MissingResource]
    model_id: str = Field(description="UUID do modelo escolhido no catálogo real.")
    model_ref: str
    fallback_model_ids: list[str] = Field(default_factory=list)
    selection_rationale: str


# ─── 5. Configuration (a Specification) ─────────────────────────────────────

SPEC_SCHEMA_VERSION = "1.0"


class SpecIdentity(Artifact):
    name: str
    description: str
    category: str


class SpecInstructions(Artifact):
    system: str = Field(description="O prompt de sistema completo.")
    behavior: list[str] = Field(description="Regras de comportamento, uma por linha.")


class SpecModel(Artifact):
    model_id: str
    model_ref: str
    fallback_model_ids: list[str] = Field(default_factory=list)
    parameters: dict[str, Any] = Field(default_factory=dict)


class SpecTool(Artifact):
    tool: str
    approval: Literal["auto", "human"] = "auto"


class SpecMemory(Artifact):
    enabled: bool = False
    type: Literal["none", "conversation", "persistent", "semantic"] = "none"


class SpecOutput(Artifact):
    format: Literal["text", "markdown", "json"] = "markdown"
    schema_: dict[str, Any] | None = Field(default=None, alias="schema")


class SpecExecution(Artifact):
    max_iterations: int = 8
    timeout_s: int = 60
    max_cost_usd: float = 0.50


class AgentSpecification(BaseModel):
    """Contrato entre o pipeline e o runtime.

    Versionado em `schema_version` para poder evoluir sem quebrar agentes já
    publicados. Não contém credencial — só referência a recurso autorizado.
    """

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    schema_version: str = SPEC_SCHEMA_VERSION
    identity: SpecIdentity
    instructions: SpecInstructions
    model: SpecModel
    tools: list[SpecTool] = Field(default_factory=list)
    memory: SpecMemory = Field(default_factory=SpecMemory)
    output: SpecOutput = Field(default_factory=SpecOutput)
    execution: SpecExecution = Field(default_factory=SpecExecution)


# ─── 6. Validation ──────────────────────────────────────────────────────────


class Check(Artifact):
    name: str
    status: Literal["passed", "warning", "failed"]
    detail: str


class ValidationArtifact(Artifact):
    status: Literal["passed", "warning", "failed"]
    checks: list[Check]

    @property
    def blocking(self) -> list[Check]:
        return [c for c in self.checks if c.status == "failed"]


# ─── 7. Evaluation ──────────────────────────────────────────────────────────


class Scenario(Artifact):
    id: str
    input: str = Field(description="A mensagem do usuário no cenário.")
    expectation: str = Field(description="O que uma boa resposta deve conter ou fazer.")
    critical: bool = Field(
        description="Verdadeiro quando falhar aqui reprova o agente, por mais alta "
        "que seja a média — segurança e requisito obrigatório."
    )


class ScenarioResult(Artifact):
    scenario_id: str
    passed: bool
    score: float = Field(ge=0, le=1)
    rationale: str
    output: str
    critical: bool = False


class EvaluationArtifact(Artifact):
    status: Literal["passed", "failed"]
    overall_score: float = Field(ge=0, le=1)
    results: list[ScenarioResult]
    issues: list[str] = Field(default_factory=list)


# ─── 8. Optimization ────────────────────────────────────────────────────────


class OptimizationArtifact(Artifact):
    applied: bool
    changes: list[str]
    rationale: str


# ─── 9. Deployment ──────────────────────────────────────────────────────────


class DeploymentArtifact(Artifact):
    agent_id: str
    agent_slug: str
    url_path: str
    version: int
    published: bool


# ─── Blueprint ──────────────────────────────────────────────────────────────


class Blueprint(BaseModel):
    """O projeto técnico: o que construir, e por quê.

    Consolida as quatro primeiras etapas. Existe separado da Specification
    para que a decisão fique auditável — a configuração diz *o que* ficou
    decidido, o blueprint diz *por quê*.
    """

    model_config = ConfigDict(extra="forbid")

    blueprint_version: str = "1.0"
    intent: IntentArtifact
    requirements: RequirementsArtifact
    architecture: ArchitectureArtifact
    discovery: DiscoveryArtifact
