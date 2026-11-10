"""Exportacao de resultados de uma execucao para CSV/JSON (analises externas)."""

from __future__ import annotations

import csv
import json
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from a11y_piaui.db.models import Municipality, RuleResult, SiteEvaluation
from a11y_piaui.logging_conf import get_logger

logger = get_logger(__name__)

_EVAL_COLUMNS = [
    "ibge_code", "municipio", "slug", "status", "site_confirmation_status",
    "requested_url", "final_url", "http_status", "ssl_invalid", "duration_ms", "attempts",
    "axe_version",
    "violations_count", "incomplete_count", "passes_count", "inapplicable_count",
    "violation_nodes_count", "error_type", "manual_exclusion_reason",
]
_RULE_COLUMNS = [
    "ibge_code", "municipio", "result_group", "rule_id", "impact",
    "nodes_count", "tags", "help_url",
]


def _filtro(session: Session, run_id: int, consolidado: bool):
    """Avaliacoes da execucao; com ``consolidado``, a final de cada municipio
    incluindo as repescagens (mesma selecao de ``metrics.queries``)."""
    if not consolidado:
        return SiteEvaluation.run_id == run_id
    from a11y_piaui.metrics.queries import final_evaluation_ids

    return SiteEvaluation.id.in_(final_evaluation_ids(session, run_id))


def _eval_rows(session: Session, run_id: int, consolidado: bool = False) -> list[dict]:
    stmt = (
        select(SiteEvaluation, Municipality)
        .join(Municipality, Municipality.id == SiteEvaluation.municipality_id)
        .where(_filtro(session, run_id, consolidado))
        .order_by(Municipality.name)
    )
    rows = []
    for ev, mun in session.execute(stmt):
        rows.append(
            {
                "ibge_code": mun.ibge_code,
                "municipio": mun.name,
                "slug": mun.slug,
                "status": ev.status.value,
                "site_confirmation_status": (
                    ev.site_confirmation_status.value if ev.site_confirmation_status else ""
                ),
                "requested_url": ev.requested_url or "",
                "final_url": ev.final_url or "",
                "http_status": ev.http_status if ev.http_status is not None else "",
                "ssl_invalid": int(bool(ev.ssl_invalid)),
                "manual_exclusion_reason": ev.manual_exclusion_reason or "",
                "duration_ms": ev.duration_ms if ev.duration_ms is not None else "",
                "attempts": ev.attempts,
                "axe_version": ev.axe_version or "",
                "violations_count": _num(ev.violations_count),
                "incomplete_count": _num(ev.incomplete_count),
                "passes_count": _num(ev.passes_count),
                "inapplicable_count": _num(ev.inapplicable_count),
                "violation_nodes_count": _num(ev.violation_nodes_count),
                "error_type": ev.error_type or "",
            }
        )
    return rows


def _rule_rows(session: Session, run_id: int, consolidado: bool = False) -> list[dict]:
    stmt = (
        select(RuleResult, Municipality)
        .join(SiteEvaluation, SiteEvaluation.id == RuleResult.site_evaluation_id)
        .join(Municipality, Municipality.id == SiteEvaluation.municipality_id)
        .where(_filtro(session, run_id, consolidado))
        .order_by(Municipality.name, RuleResult.result_group, RuleResult.rule_id)
    )
    rows = []
    for rule, mun in session.execute(stmt):
        rows.append(
            {
                "ibge_code": mun.ibge_code,
                "municipio": mun.name,
                "result_group": rule.result_group.value,
                "rule_id": rule.rule_id,
                "impact": rule.impact or "",
                "nodes_count": rule.nodes_count,
                "tags": "|".join(rule.tags or []),
                "help_url": rule.help_url or "",
            }
        )
    return rows


def _num(value: int | None) -> int | str:
    return value if value is not None else ""


def _write_csv(path: Path, columns: list[str], rows: list[dict]) -> None:
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)


def export_run_results(
    session: Session, run_id: int, *, out_dir: Path, fmt: str = "csv", consolidado: bool = False
) -> list[Path]:
    """Exporta avaliacoes, regras e presenca digital da execucao ``run_id``.

    Por padrao (``export run``) saem so as avaliacoes da propria execucao. Com
    ``consolidado=True`` (``auditoria relatorio``) sai a avaliacao final de cada
    municipio, com as repescagens, como nas metricas, figuras e painel.
    """
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    from a11y_piaui.metrics.presence import PRESENCE_COLUMNS, presence_report

    evals = _eval_rows(session, run_id, consolidado)
    rules = _rule_rows(session, run_id, consolidado)
    presence = presence_report(session, run_id).rows
    paths: list[Path] = []

    if fmt == "json":
        eval_path = out_dir / f"run_{run_id}_evaluations.json"
        rule_path = out_dir / f"run_{run_id}_rules.json"
        pres_path = out_dir / f"run_{run_id}_presenca.json"
        eval_path.write_text(json.dumps(evals, ensure_ascii=False, indent=2), encoding="utf-8")
        rule_path.write_text(json.dumps(rules, ensure_ascii=False, indent=2), encoding="utf-8")
        pres_path.write_text(
            json.dumps(presence, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        paths += [eval_path, rule_path, pres_path]
    elif fmt == "csv":
        eval_path = out_dir / f"run_{run_id}_evaluations.csv"
        rule_path = out_dir / f"run_{run_id}_rules.csv"
        pres_path = out_dir / f"run_{run_id}_presenca.csv"
        _write_csv(eval_path, _EVAL_COLUMNS, evals)
        _write_csv(rule_path, _RULE_COLUMNS, rules)
        _write_csv(pres_path, PRESENCE_COLUMNS, presence)
        paths += [eval_path, rule_path, pres_path]
    else:
        raise ValueError(f"formato invalido: {fmt!r} (use csv ou json)")

    logger.info("execucao %d exportada (%s): %s", run_id, fmt, ", ".join(map(str, paths)))
    return paths
