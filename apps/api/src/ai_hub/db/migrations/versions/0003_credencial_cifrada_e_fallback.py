"""F1: credencial cifrada no banco, prioridade de provedor e cadeia de fallback

Emenda à ADR-0007 registrada na ADR-0025: o segredo passa a poder ser digitado
na interface e guardado aqui, cifrado com AES-GCM por chave derivada de
`APP_SECRET_KEY` — que continua fora do banco. `ref` fica nulável porque só
credencial de backend externo a usa.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-02 14:16:18.606997
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("credentials", sa.Column("secret_ciphertext", sa.LargeBinary(), nullable=True))
    op.add_column("credentials", sa.Column("secret_nonce", sa.LargeBinary(), nullable=True))
    op.add_column("credentials", sa.Column("key_id", sa.String(length=32), nullable=True))
    op.add_column("credentials", sa.Column("hint", sa.String(length=40), nullable=True))
    op.alter_column(
        "credentials",
        "backend",
        existing_type=sa.VARCHAR(length=20),
        server_default="db",
        existing_nullable=False,
    )
    op.alter_column("credentials", "ref", existing_type=sa.TEXT(), nullable=True)
    op.add_column("models", sa.Column("fallback_order", sa.Integer(), nullable=True))
    op.create_index("ix_models_fallback", "models", ["provider_id", "fallback_order"], unique=False)
    op.add_column(
        "providers", sa.Column("priority", sa.Integer(), server_default="100", nullable=False)
    )


def downgrade() -> None:
    op.drop_column("providers", "priority")
    op.drop_index("ix_models_fallback", table_name="models")
    op.drop_column("models", "fallback_order")
    op.alter_column("credentials", "ref", existing_type=sa.TEXT(), nullable=False)
    op.alter_column(
        "credentials",
        "backend",
        existing_type=sa.VARCHAR(length=20),
        server_default=None,
        existing_nullable=False,
    )
    op.drop_column("credentials", "hint")
    op.drop_column("credentials", "key_id")
    op.drop_column("credentials", "secret_nonce")
    op.drop_column("credentials", "secret_ciphertext")
