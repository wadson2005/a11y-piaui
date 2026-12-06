"""Carga de dados de referência (camada de interpretação, não do axe-core)."""

from __future__ import annotations

import csv
from importlib.resources import files

from sqlalchemy import select
from sqlalchemy.orm import Session

from a11y_piaui.db.models import WcagCriterion
from a11y_piaui.logging_conf import get_logger

logger = get_logger(__name__)

_WCAG_CSV = files("a11y_piaui.data").joinpath("wcag_2_1.csv")

# Procedência do mapeamento axe_tag -> critério WCAG (camada de interpretação).
WCAG_SOURCE = "W3C Web Content Accessibility Guidelines (WCAG) 2.1 - W3C Recommendation"
WCAG_SOURCE_URL = "https://www.w3.org/TR/WCAG21/"
# Início das atividades do TCC (estudos, pesquisa de ferramentas, escolha das tecnologias);
# não necessariamente o dia exato da consulta ao WCAG, que não foi registrado.
# Ver docs/MODELO_DE_DADOS.md, seção 6.
WCAG_RETRIEVED_AT = "2026-01-15"


def seed_wcag_criteria(session: Session) -> int:
    """Popula ``wcag_criteria`` a partir do CSV curado. Idempotente (upsert por tag)."""
    existing = {c.axe_tag: c for c in session.scalars(select(WcagCriterion))}
    count = 0
    with _WCAG_CSV.open(encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            tag = row["axe_tag"].strip()
            crit = existing.get(tag) or WcagCriterion(axe_tag=tag)
            crit.wcag_version = row["wcag_version"].strip()
            crit.success_criterion = row["success_criterion"].strip()
            crit.level = row["level"].strip()
            crit.title = row["title"].strip()
            crit.source = WCAG_SOURCE
            crit.source_url = WCAG_SOURCE_URL
            crit.retrieved_at = WCAG_RETRIEVED_AT
            if tag not in existing:
                session.add(crit)
            count += 1
    session.flush()
    logger.info(
        "seed WCAG: %d criterios carregados (fonte: %s, consulta %s)",
        count, WCAG_SOURCE_URL, WCAG_RETRIEVED_AT,
    )
    return count
