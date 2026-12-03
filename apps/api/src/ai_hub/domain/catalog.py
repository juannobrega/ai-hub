"""Quais modelos estão **em serviço** — uma definição, um lugar.

Havia duas definições concorrentes de "disponível", e elas divergiam:

- a cadeia de fallback do runtime exigia `fallback_order IS NOT NULL`, isto é,
  o modelo estar na ordem de chamada configurada na tela de Provedores;
- a seleção de modelo do pipeline exigia apenas `enabled`.

A divergência não era teórica. Tirar um modelo da cadeia limpa a ordem mas
deixa `enabled = True` — então modelos que o usuário havia removido
continuavam elegíveis para o pipeline. Num workspace com dois modelos
configurados e nove habilitados, o pipeline projetou agentes sobre
`claude-sonnet-5.5` e `claude-opus-5`, que ninguém pôs em serviço, enquanto o
`claude-haiku-5-5` configurado ficava de fora. Custo real: `opus-5` é
cinquenta vezes o preço por token do `haiku-5-5`.

"Em serviço" é o que a pessoa colocou na cadeia. Estar no catálogo é saber
que o modelo existe; estar na cadeia é autorizar o seu uso.
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import ColumnElement, select
from sqlalchemy.ext.asyncio import AsyncSession

from ai_hub.db.models import Model, Provider


def in_service(workspace_id: UUID) -> list[ColumnElement[bool]]:
    """Condições de "modelo utilizável agora", para compor numa consulta.

    `fallback_order IS NOT NULL` é a que carrega o sentido: é a marca que a
    tela de Provedores deixa quando alguém põe o modelo na ordem de chamada.
    """
    return [
        Provider.workspace_id == workspace_id,
        Provider.enabled.is_(True),
        Provider.archived_at.is_(None),
        Model.enabled.is_(True),
        Model.deprecated_at.is_(None),
        Model.modality == "chat",
        Model.fallback_order.isnot(None),
    ]


async def models_in_service(
    session: AsyncSession, workspace_id: UUID, *, extra: list[Any] | None = None
) -> list[Model]:
    """Os modelos em serviço, na ordem de chamada configurada."""
    linhas = (
        await session.execute(
            select(Model)
            .join(Provider, Provider.id == Model.provider_id)
            .where(*in_service(workspace_id), *(extra or []))
            .order_by(Provider.priority, Model.fallback_order, Model.model_ref)
        )
    ).scalars()
    return list(linhas)


SEM_MODELO = (
    "Nenhum modelo está em serviço neste workspace. Em Configurações → "
    "Provedores, adicione ao menos um modelo à ordem de chamada de um "
    "provedor — habilitar o modelo no catálogo não basta, é a posição na "
    "cadeia que autoriza o uso."
)
"""A mensagem precisa dizer *o que fazer*, e precisa desfazer a confusão entre
habilitar e pôr em serviço — que foi exatamente a confusão que o código
tinha."""
