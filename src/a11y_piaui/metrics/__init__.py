"""Métricas derivadas. NÃO materializadas: sempre recalculáveis a partir de
SiteEvaluation / RuleResult / RuleResultNode (e, em última instância, do bruto).
"""

from a11y_piaui.metrics.presence import PresenceReport, presence_report
from a11y_piaui.metrics.queries import (
    compare_runs,
    municipality_history,
    run_summary,
    top_rules,
    violations_by_impact,
    wcag_breakdown,
)

__all__ = [
    "run_summary",
    "violations_by_impact",
    "top_rules",
    "municipality_history",
    "compare_runs",
    "wcag_breakdown",
    "presence_report",
    "PresenceReport",
]
