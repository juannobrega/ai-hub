"""Etapa 6 — Validation & Security.

Determinística, sem LLM: verificar se um modelo existe no catálogo é consulta,
não interpretação. Pedir isso a um LLM introduziria incerteza exatamente na
etapa cuja função é removê-la.

Quatro camadas, na ordem em que fazem sentido: schema, configuração (o que foi
referenciado existe?), consistência (o que foi pedido é suportado?) e
segurança.
"""

from uuid import UUID

from pydantic import ValidationError
from sqlalchemy import select

from ai_hub.db.models import Model, Provider
from ai_hub.pipeline.contracts import (
    AgentSpecification,
    Check,
    RequirementsArtifact,
    StepName,
    ValidationArtifact,
)
from ai_hub.pipeline.steps.base import StepContext, StepOutcome
from ai_hub.runtime.tools import NATIVE_TOOLS


class ValidationStep:
    name = StepName.VALIDATION

    async def run(self, ctx: StepContext) -> StepOutcome:
        bruto = ctx.artifact(StepName.CONFIGURATION)
        checks: list[Check] = []

        # 1. Schema
        try:
            spec = AgentSpecification.model_validate(bruto)
            checks.append(Check(name="schema", status="passed", detail="Specification válida."))
        except ValidationError as exc:
            problemas = "; ".join(
                f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in exc.errors()[:5]
            )
            return StepOutcome(
                artifact=ValidationArtifact(
                    status="failed",
                    checks=[Check(name="schema", status="failed", detail=problemas)],
                ).model_dump(mode="json")
            )

        # 2. Configuração: o que a spec referencia existe e está habilitado?
        checks.append(await self._check_model(ctx, spec))
        checks.append(self._check_tools(spec))

        # 3. Consistência: o que os requisitos pedem é suportado?
        checks.append(self._check_consistency(ctx, spec))

        # 4. Segurança
        checks.extend(self._check_security(spec))

        # 5. Instruções
        checks.append(self._check_instructions(spec))

        status = (
            "failed"
            if any(c.status == "failed" for c in checks)
            else "warning"
            if any(c.status == "warning" for c in checks)
            else "passed"
        )
        return StepOutcome(
            artifact=ValidationArtifact(status=status, checks=checks).model_dump(mode="json")
        )

    async def _check_model(self, ctx: StepContext, spec: AgentSpecification) -> Check:
        try:
            model_id = UUID(spec.model.model_id)
        except ValueError:
            return Check(
                name="modelo",
                status="failed",
                detail=f"Identificador de modelo inválido: {spec.model.model_id!r}.",
            )

        modelo = (
            await ctx.session.execute(
                select(Model)
                .join(Provider, Provider.id == Model.provider_id)
                .where(
                    Model.id == model_id,
                    Provider.workspace_id == ctx.workspace_id,
                )
            )
        ).scalar_one_or_none()

        if modelo is None:
            return Check(
                name="modelo",
                status="failed",
                detail="O modelo escolhido não existe no catálogo deste workspace.",
            )
        if not modelo.enabled:
            return Check(
                name="modelo",
                status="failed",
                detail=f"O modelo '{modelo.model_ref}' não está habilitado.",
            )
        if spec.tools and not modelo.supports_tools:
            return Check(
                name="modelo",
                status="failed",
                detail=(
                    f"O agente tem ferramentas, mas '{modelo.model_ref}' não suporta "
                    "chamada de ferramenta."
                ),
            )
        return Check(name="modelo", status="passed", detail=f"{modelo.model_ref} disponível.")

    def _check_tools(self, spec: AgentSpecification) -> Check:
        desconhecidas = [t.tool for t in spec.tools if t.tool not in NATIVE_TOOLS]
        if desconhecidas:
            return Check(
                name="ferramentas",
                status="failed",
                detail=f"Ferramentas inexistentes: {', '.join(desconhecidas)}.",
            )
        return Check(
            name="ferramentas",
            status="passed",
            detail=f"{len(spec.tools)} ferramenta(s) resolvida(s).",
        )

    def _check_consistency(self, ctx: StepContext, spec: AgentSpecification) -> Check:
        requisitos = RequirementsArtifact.model_validate(ctx.artifact(StepName.REQUIREMENTS))
        avisos: list[str] = []

        texto = f"{spec.instructions.system} {' '.join(spec.instructions.behavior)}".lower()
        if not spec.tools and any(
            p in texto for p in ("ferramenta", "consultar o sistema", "buscar em")
        ):
            avisos.append("As instruções mencionam ferramentas, mas nenhuma foi associada.")
        if spec.execution.timeout_s < requisitos.non_functional.max_execution_time_s:
            avisos.append(
                f"O timeout ({spec.execution.timeout_s}s) é menor que o tempo máximo "
                f"pedido nos requisitos ({requisitos.non_functional.max_execution_time_s}s)."
            )
        if spec.output.format != requisitos.non_functional.response_format:
            avisos.append(
                f"Formato de saída ({spec.output.format}) difere do pedido "
                f"({requisitos.non_functional.response_format})."
            )

        if avisos:
            return Check(name="consistência", status="warning", detail=" ".join(avisos))
        return Check(
            name="consistência",
            status="passed",
            detail="A configuração atende aos requisitos levantados.",
        )

    def _check_security(self, spec: AgentSpecification) -> list[Check]:
        checks: list[Check] = []

        # Credencial na Specification é falha grave: ela é versionada, exibida
        # na interface e exportável.
        texto = spec.model_dump_json().lower()
        pistas = ("sk-ant-", "sk-or-", "api_key", "apikey", "password", "secret")
        vazou = [p for p in pistas if p in texto]
        checks.append(
            Check(
                name="segredos",
                status="failed" if vazou else "passed",
                detail=(
                    f"A Specification parece conter credencial: {', '.join(vazou)}."
                    if vazou
                    else "Nenhuma credencial na Specification."
                ),
            )
        )

        limites_ok = (
            0 < spec.execution.max_iterations <= 20
            and 0 < spec.execution.timeout_s <= 600
            and 0 < spec.execution.max_cost_usd <= 10
        )
        checks.append(
            Check(
                name="limites",
                status="passed" if limites_ok else "failed",
                detail=(
                    f"{spec.execution.max_iterations} iterações, "
                    f"{spec.execution.timeout_s}s, US$ {spec.execution.max_cost_usd}."
                    if limites_ok
                    else "Limites de execução fora da faixa permitida."
                ),
            )
        )
        return checks

    def _check_instructions(self, spec: AgentSpecification) -> Check:
        system = spec.instructions.system.strip()
        if len(system) < 60:
            return Check(
                name="instruções",
                status="failed",
                detail="O prompt de sistema é curto demais para definir comportamento.",
            )
        if len(system) > 20_000:
            return Check(
                name="instruções",
                status="warning",
                detail="Prompt muito longo: instrução supérflua compete com a que importa.",
            )
        return Check(
            name="instruções",
            status="passed",
            detail=f"{len(system)} caracteres, {len(spec.instructions.behavior)} regras.",
        )
