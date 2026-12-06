"""Operacoes de banco expostas pela CLI (migrações / bootstrap)."""

from __future__ import annotations

import os
from pathlib import Path

from alembic import command
from alembic.config import Config

from a11y_piaui.config import PROJECT_ROOT, get_settings
from a11y_piaui.db.base import Base, get_engine, session_scope
from a11y_piaui.db.seed import seed_wcag_criteria
from a11y_piaui.logging_conf import get_logger

logger = get_logger(__name__)


def _alembic_config() -> Config:
    cfg = Config(str(PROJECT_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(PROJECT_ROOT / "migrations"))
    cfg.set_main_option("sqlalchemy.url", get_settings().database_url)
    return cfg


def usar_banco(caminho: Path) -> None:
    """Aponta a configuração e as conexões deste processo para outro arquivo SQLite."""
    from a11y_piaui import config
    from a11y_piaui.db import base

    os.environ["DATABASE_URL"] = f"sqlite:///{Path(caminho).expanduser().resolve().as_posix()}"
    for cached in (config.get_settings, base.get_engine, base._session_factory):
        cached.cache_clear()


def upgrade(revision: str = "head") -> None:
    command.upgrade(_alembic_config(), revision)
    logger.info("migracoes aplicadas ate %s", revision)


def downgrade(revision: str) -> None:
    command.downgrade(_alembic_config(), revision)


def current() -> None:
    command.current(_alembic_config(), verbose=True)


def create_all_dev() -> None:
    """Bootstrap rápido para desenvolvimento (sem Alembic). Cria e marca head."""
    Base.metadata.create_all(bind=get_engine())
    command.stamp(_alembic_config(), "head")
    logger.info("schema criado via create_all e marcado como head")


def seed_reference_data() -> int:
    with session_scope() as session:
        return seed_wcag_criteria(session)

