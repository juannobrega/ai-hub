"""Etapa 1-A — Viabilidade.

Confere o que o pedido exige contra o que a plataforma consegue fazer hoje, e
para o pipeline quando a resposta é não.

Existe para impedir uma falha que é pior do que falhar: sem esta etapa,
alguém pede um agente que gere vídeo e o pipeline entrega, oito etapas
depois, um agente de texto que *descreve* vídeos. Passa na validação, passa
na avaliação — porque o avaliador também é de texto — e só se revela errado
quando a pessoa conversa com ele. Barato de evitar aqui, caro de descobrir
lá.

Nenhuma chamada de modelo: a etapa de intenção já escolheu as capacidades de
um vocabulário fechado, e aqui é consulta de dicionário. Perguntar a um LLM
se o Hub tem integração de vídeo seria pedir opinião sobre um fato que está
no código.
"""

from typing import Any

from ai_hub.domain.capabilities import Capability, assess
from ai_hub.pipeline.contracts import (
    CapabilityCheck,
    FeasibilityArtifact,
    IntentArtifact,
    StepName,
)
from ai_hub.pipeline.steps.base import StepContext, StepFailedError, StepOutcome


def _para_check(status: Any) -> CapabilityCheck:
    return CapabilityCheck(
        capability=str(status.capability),
        label=status.label,
        availability=str(status.availability),
        reason=status.reason,
        alternative=status.alternative,
        phase=status.phase,
    )


def _mensagem(bloqueios: list[CapabilityCheck]) -> str:
    """A recusa precisa dizer três coisas: o que não dá, por quê, e o que
    fazer em vez disso. Sem a terceira, a pessoa fica sem saída."""
    linhas: list[str] = []
    for item in bloqueios:
        prefixo = (
            f"ainda não dá para {item.label} (previsto para a fase {item.phase})"
            if item.availability == "planned" and item.phase
            else f"não dá para {item.label}"
        )
        texto = f"{prefixo}: {item.reason}"
        if item.alternative:
            texto += f" O que dá para fazer: {item.alternative}"
        linhas.append(texto)

    cabeca = (
        "O pedido exige algo que a plataforma não faz hoje."
        if len(linhas) == 1
        else f"O pedido exige {len(linhas)} coisas que a plataforma não faz hoje."
    )
    return cabeca + "\n\n" + "\n\n".join(f"— {linha[0].upper()}{linha[1:]}" for linha in linhas)


class FeasibilityStep:
    name = StepName.FEASIBILITY

    async def run(self, ctx: StepContext) -> StepOutcome:
        intent = IntentArtifact.model_validate(ctx.artifact(StepName.INTENT))
        situacao = await assess(ctx.session, ctx.workspace_id)

        conferidas: list[CapabilityCheck] = []
        bloqueios: list[CapabilityCheck] = []
        desconhecidas: list[str] = []

        for nome in intent.required_capabilities:
            try:
                capacidade = Capability(nome)
            except ValueError:
                # Fora do vocabulário: registra e segue. Reprovar o pedido por
                # causa de um rótulo que o modelo inventou puniria a pessoa
                # por um erro que não é dela.
                desconhecidas.append(nome)
                continue
            status = situacao.get(capacidade)
            if status is None:
                desconhecidas.append(nome)
                continue
            check = _para_check(status)
            conferidas.append(check)
            if status.blocks:
                bloqueios.append(check)

        if bloqueios:
            raise StepFailedError(_mensagem(bloqueios), retryable=False)

        if not conferidas:
            resumo = "Nada além de texto é exigido — a plataforma atende."
        else:
            parciais = [c for c in conferidas if c.availability == "partial"]
            resumo = f"{len(conferidas)} capacidades conferidas, todas atendidas."
            if parciais:
                resumo += f" Com ressalva em {len(parciais)}: " + "; ".join(
                    f"{c.label} — {c.reason}" for c in parciais
                )

        artefato = FeasibilityArtifact(
            feasible=True,
            checked=conferidas,
            blocking=[],
            unknown=desconhecidas,
            summary=resumo,
        )
        return StepOutcome(artifact=artefato.model_dump(mode="json"))
