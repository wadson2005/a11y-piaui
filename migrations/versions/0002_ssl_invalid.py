"""Coluna site_evaluations.ssl_invalid (certificado SSL inválido).

Idempotente: bancos criados do zero já recebem a coluna via 0001 (create_all a
partir dos modelos); bancos existentes recebem a coluna aqui.

Revision ID: 0002
Revises: 0001
Create Date: 2026-09-30
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _columns() -> set[str]:
    return {c["name"] for c in sa.inspect(op.get_bind()).get_columns("site_evaluations")}


def upgrade() -> None:
    if "ssl_invalid" not in _columns():
        with op.batch_alter_table("site_evaluations") as batch:
            batch.add_column(
                sa.Column("ssl_invalid", sa.Boolean(), nullable=False, server_default="0")
            )


def downgrade() -> None:
    if "ssl_invalid" in _columns():
        with op.batch_alter_table("site_evaluations") as batch:
            batch.drop_column("ssl_invalid")
