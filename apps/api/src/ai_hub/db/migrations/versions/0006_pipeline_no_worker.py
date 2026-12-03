"""F1: pipeline executado pelo worker

A execução do pipeline estava amarrada à conexão HTTP do SSE: fechar a aba
matava a criação no meio e deixava o registro preso em `running` para sempre,
sem ninguém para destravá-lo.

Duas colunas resolvem o acompanhamento e a recuperação:

- `job_id` liga o registro ao trabalho enfileirado, para auditoria.
- `heartbeat_at` é atualizado pelo worker a cada etapa. É o que permite
  distinguir "está rodando" de "morreu rodando" — sem isso, um pipeline
  travado é indistinguível de um pipeline lento, e nenhum dos dois pode ser
  retomado com segurança.

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-03
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("agent_pipelines", sa.Column("job_id", sa.String(length=64), nullable=True))
    op.add_column(
        "agent_pipelines",
        sa.Column("heartbeat_at", sa.DateTime(timezone=True), nullable=True),
    )
    # Encontrar pipelines vivos é consulta de rotina do recuperador, e sem
    # índice ela varre a tabela inteira a cada passagem.
    op.create_index(
        "ix_pipelines_vivos",
        "agent_pipelines",
        ["heartbeat_at"],
        postgresql_where=sa.text("status in ('queued','running')"),
    )


def downgrade() -> None:
    op.drop_index("ix_pipelines_vivos", table_name="agent_pipelines")
    op.drop_column("agent_pipelines", "heartbeat_at")
    op.drop_column("agent_pipelines", "job_id")
