"""Schema inicial do pipeline de avaliacao de acessibilidade.

Cria todas as tabelas a partir dos metadados dos modelos (fonte unica de
verdade). Migracoes seguintes devem usar ``alembic revision --autogenerate``.

Revision ID: 0001
Revises:
Create Date: 2026-01-01
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

from a11y_piaui.db import models  # noqa: F401 - registra tabelas
from a11y_piaui.db.base import Base

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    Base.metadata.create_all(bind=op.get_bind())


def downgrade() -> None:
    Base.metadata.drop_all(bind=op.get_bind())
