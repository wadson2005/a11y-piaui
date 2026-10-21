"""Colunas site_evaluations.manual_exclusion_reason / manual_exclusion_at (ADR-023).

Idempotente, como a 0002: bancos criados do zero ja recebem as colunas via 0001
(create_all a partir dos modelos); bancos existentes recebem aqui.

Revision ID: 0003
Revises: 0002
Create Date: 2026-10-21
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_NEW_COLUMNS = {
    "manual_exclusion_reason": sa.Text(),
    "manual_exclusion_at": sa.DateTime(timezone=True),
}


def _columns() -> set[str]:
    return {c["name"] for c in sa.inspect(op.get_bind()).get_columns("site_evaluations")}


def upgrade() -> None:
    missing = [name for name in _NEW_COLUMNS if name not in _columns()]
    if missing:
        with op.batch_alter_table("site_evaluations") as batch:
            for name in missing:
                batch.add_column(sa.Column(name, _NEW_COLUMNS[name], nullable=True))


def downgrade() -> None:
    present = [name for name in _NEW_COLUMNS if name in _columns()]
    if present:
        with op.batch_alter_table("site_evaluations") as batch:
            for name in present:
                batch.drop_column(name)
