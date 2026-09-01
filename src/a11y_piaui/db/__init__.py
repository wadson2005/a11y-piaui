"""Camada de banco de dados: engine, sessao e modelos ORM."""

from a11y_piaui.db.base import Base, get_engine, session_scope
from a11y_piaui.db.models import (
    EvaluationRun,
    Municipality,
    MunicipalitySite,
    RawAxeResult,
    RuleResult,
    RuleResultNode,
    SiteEvaluation,
    UrlCandidate,
    WcagCriterion,
)

__all__ = [
    "Base",
    "get_engine",
    "session_scope",
    "EvaluationRun",
    "Municipality",
    "MunicipalitySite",
    "RawAxeResult",
    "RuleResult",
    "RuleResultNode",
    "SiteEvaluation",
    "UrlCandidate",
    "WcagCriterion",
]
