"""Consultas analiticas sobre uma ou mais execucoes.

Nota metodologica: estas funcoes reportam RESULTADOS DE AVALIACAO AUTOMATIZADA.
Nao expressam "conformidade formal" nem "percentual de acessibilidade" de um
site. ``incomplete`` e reportado a parte, como indicador de risco.
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from a11y_piaui.db.models import (
    Municipality,
    RuleResult,
    SiteEvaluation,
    WcagCriterion,
)
from a11y_piaui.enums import (
    IMPACT_ORDER,
    ConfirmationStatus,
    ResultGroup,
    SiteEvaluationStatus,
)
from a11y_piaui.metrics.presence import run_chain


@dataclass(slots=True)
class RunSummary:
    run_id: int
    total_evaluations: int
    successful: int  # sucesso do axe-core, sem as exclusoes manuais
    manually_excluded: int  # ADR-023: axe-core rodou, mas a pagina nao e o portal
    failed: int
    skipped_no_url: int
    no_digital_presence: int
    sites_with_violations: int
    total_violations: int
    total_violation_nodes: int
    total_incomplete: int
    total_passes: int
    total_inapplicable: int
    distinct_rules_violated: int
    avg_duration_ms: float | None
    # avaliacoes com sucesso segundo o grau de confirmacao da URL (snapshot)
    success_on_confirmed_url: int
    success_on_auto_selected_url: int


def _success_filter():
    """Avaliacoes que entram nas metricas: sucesso e sem exclusao manual (ADR-023)."""
    return and_(
        SiteEvaluation.status == SiteEvaluationStatus.SUCCESS,
        SiteEvaluation.manual_exclusion_reason.is_(None),
    )


def final_evaluation_ids(session: Session, run_id: int) -> list[int]:
    """Avaliacao final de cada municipio na execucao ``run_id`` + repescagens.

    Mesmo criterio de ``presence_report``: vale a avaliacao mais recente
    (``started_at``/``created_at``, desempate por id). Assim um municipio que
    falhou na execucao principal e teve sucesso na repescagem conta uma vez,
    com o resultado da repescagem.
    """
    rows = session.execute(
        select(
            SiteEvaluation.id,
            SiteEvaluation.municipality_id,
            SiteEvaluation.started_at,
            SiteEvaluation.created_at,
        ).where(SiteEvaluation.run_id.in_(run_chain(session, run_id)))
    ).all()
    final: dict[int, tuple] = {}
    for ev_id, mun_id, started, created in rows:
        key = (started or created, ev_id)
        if mun_id not in final or key > final[mun_id]:
            final[mun_id] = key
    return sorted(key[1] for key in final.values())


def _in_run(session: Session, run_id: int):
    """Filtro: avaliacoes finais da execucao, repescagens incluidas."""
    return SiteEvaluation.id.in_(final_evaluation_ids(session, run_id))


def run_summary(session: Session, run_id: int) -> RunSummary:
    in_run = _in_run(session, run_id)
    status_counts = dict(
        session.execute(
            select(SiteEvaluation.status, func.count())
            .where(in_run)
            .group_by(SiteEvaluation.status)
        ).all()
    )
    agg = session.execute(
        select(
            func.count(SiteEvaluation.id),
            func.coalesce(func.sum(SiteEvaluation.violations_count), 0),
            func.coalesce(func.sum(SiteEvaluation.violation_nodes_count), 0),
            func.coalesce(func.sum(SiteEvaluation.incomplete_count), 0),
            func.coalesce(func.sum(SiteEvaluation.passes_count), 0),
            func.coalesce(func.sum(SiteEvaluation.inapplicable_count), 0),
            func.avg(SiteEvaluation.duration_ms),
        ).where(in_run, _success_filter())
    ).one()

    sites_with_violations = (
        session.scalar(
            select(func.count(SiteEvaluation.id)).where(
                in_run,
                _success_filter(),
                SiteEvaluation.violations_count > 0,
            )
        )
        or 0
    )
    distinct_rules = (
        session.scalar(
            select(func.count(func.distinct(RuleResult.rule_id)))
            .join(SiteEvaluation, SiteEvaluation.id == RuleResult.site_evaluation_id)
            .where(
                in_run,
                _success_filter(),
                RuleResult.result_group == ResultGroup.VIOLATIONS,
            )
        )
        or 0
    )
    manually_excluded = (
        session.scalar(
            select(func.count(SiteEvaluation.id)).where(
                in_run,
                SiteEvaluation.status == SiteEvaluationStatus.SUCCESS,
                SiteEvaluation.manual_exclusion_reason.is_not(None),
            )
        )
        or 0
    )

    def count_for(*statuses: SiteEvaluationStatus) -> int:
        return sum(status_counts.get(s, 0) for s in statuses)

    conf_counts = dict(
        session.execute(
            select(SiteEvaluation.site_confirmation_status, func.count())
            .where(in_run, _success_filter())
            .group_by(SiteEvaluation.site_confirmation_status)
        ).all()
    )

    def conf_count(status: ConfirmationStatus) -> int:
        return sum(v for k, v in conf_counts.items() if k == status)

    return RunSummary(
        run_id=run_id,
        total_evaluations=sum(status_counts.values()),
        successful=count_for(SiteEvaluationStatus.SUCCESS) - manually_excluded,
        manually_excluded=manually_excluded,
        failed=sum(status_counts.values())
        - count_for(
            SiteEvaluationStatus.SUCCESS,
            SiteEvaluationStatus.SKIPPED_NO_URL,
            SiteEvaluationStatus.NO_DIGITAL_PRESENCE,
        ),
        skipped_no_url=count_for(SiteEvaluationStatus.SKIPPED_NO_URL),
        no_digital_presence=count_for(SiteEvaluationStatus.NO_DIGITAL_PRESENCE),
        sites_with_violations=sites_with_violations,
        total_violations=int(agg[1]),
        total_violation_nodes=int(agg[2]),
        total_incomplete=int(agg[3]),
        total_passes=int(agg[4]),
        total_inapplicable=int(agg[5]),
        distinct_rules_violated=distinct_rules,
        avg_duration_ms=float(agg[6]) if agg[6] is not None else None,
        success_on_confirmed_url=conf_count(ConfirmationStatus.MANUALLY_CONFIRMED),
        success_on_auto_selected_url=conf_count(ConfirmationStatus.AUTO_SELECTED),
    )


def violations_by_impact(session: Session, run_id: int) -> dict[str, int]:
    """Nós afetados por nivel de severidade (violations)."""
    rows = session.execute(
        select(RuleResult.impact, func.coalesce(func.sum(RuleResult.nodes_count), 0))
        .join(SiteEvaluation, SiteEvaluation.id == RuleResult.site_evaluation_id)
        .where(
            _in_run(session, run_id),
            _success_filter(),
            RuleResult.result_group == ResultGroup.VIOLATIONS,
        )
        .group_by(RuleResult.impact)
    ).all()
    out = {"minor": 0, "moderate": 0, "serious": 0, "critical": 0, "unknown": 0}
    for impact, total in rows:
        key = impact.value if hasattr(impact, "value") else (impact or "unknown")
        out[key] = int(total)
    return dict(sorted(out.items(), key=lambda kv: IMPACT_ORDER.get(kv[0], 99)))


def top_rules(
    session: Session,
    run_id: int,
    *,
    group: ResultGroup = ResultGroup.VIOLATIONS,
    limit: int | None = 20,
) -> list[dict]:
    """Regras mais recorrentes: sites afetados, % de sites e total de nós."""
    in_run = _in_run(session, run_id)
    total_success = (
        session.scalar(
            select(func.count(SiteEvaluation.id)).where(in_run, _success_filter())
        )
        or 0
    )
    stmt = (
        select(
            RuleResult.rule_id,
            func.max(RuleResult.impact),
            func.max(RuleResult.description),
            func.max(RuleResult.help),
            func.max(RuleResult.help_url),
            func.count(func.distinct(SiteEvaluation.municipality_id)),
            func.coalesce(func.sum(RuleResult.nodes_count), 0),
        )
        .join(SiteEvaluation, SiteEvaluation.id == RuleResult.site_evaluation_id)
        .where(
            in_run,
            _success_filter(),
            RuleResult.result_group == group,
        )
        .group_by(RuleResult.rule_id)
        .order_by(func.count(func.distinct(SiteEvaluation.municipality_id)).desc())
    )
    if limit:
        stmt = stmt.limit(limit)

    out: list[dict] = []
    for rule_id, impact, description, help_text, help_url, sites, nodes in session.execute(stmt):
        out.append(
            {
                "rule_id": rule_id,
                "impact": impact,
                "description": description,
                "help": help_text,
                "help_url": help_url,
                "sites_affected": int(sites),
                "pct_sites": round(100 * sites / total_success, 1) if total_success else 0.0,
                "total_nodes": int(nodes),
            }
        )
    return out


def municipality_history(session: Session, slug: str) -> list[dict]:
    """Evolucao das contagens de um municipio ao longo das execucoes."""
    rows = session.execute(
        select(
            SiteEvaluation.run_id,
            SiteEvaluation.created_at,
            SiteEvaluation.status,
            SiteEvaluation.violations_count,
            SiteEvaluation.incomplete_count,
            SiteEvaluation.passes_count,
            SiteEvaluation.inapplicable_count,
        )
        .join(Municipality, Municipality.id == SiteEvaluation.municipality_id)
        .where(Municipality.slug == slug)
        .order_by(SiteEvaluation.run_id)
    ).all()
    return [
        {
            "run_id": r.run_id,
            "date": r.created_at.isoformat(),
            "status": r.status.value,
            "violations": r.violations_count,
            "incomplete": r.incomplete_count,
            "passes": r.passes_count,
            "inapplicable": r.inapplicable_count,
        }
        for r in rows
    ]


def compare_runs(session: Session, base_run_id: int, target_run_id: int) -> dict:
    """Diferenca por municipio (violations) entre duas execucoes."""

    def by_municipality(run_id: int) -> dict[int, int]:
        rows = session.execute(
            select(SiteEvaluation.municipality_id, SiteEvaluation.violations_count).where(
                SiteEvaluation.run_id == run_id, _success_filter()
            )
        ).all()
        return {mid: (v or 0) for mid, v in rows}

    base = by_municipality(base_run_id)
    target = by_municipality(target_run_id)
    names = dict(session.execute(select(Municipality.id, Municipality.name)).all())

    changes: list[dict] = []
    for mid in sorted(set(base) | set(target)):
        b = base.get(mid)
        t = target.get(mid)
        if b is None or t is None or b == t:
            if b != t:
                changes.append(
                    {"municipio": names.get(mid), "base": b, "target": t, "delta": None}
                )
            continue
        changes.append(
            {"municipio": names.get(mid), "base": b, "target": t, "delta": t - b}
        )
    improved = sum(1 for c in changes if c["delta"] is not None and c["delta"] < 0)
    worsened = sum(1 for c in changes if c["delta"] is not None and c["delta"] > 0)
    return {
        "base_run_id": base_run_id,
        "target_run_id": target_run_id,
        "improved": improved,
        "worsened": worsened,
        "changes": changes,
    }


def wcag_breakdown(session: Session, run_id: int) -> list[dict]:
    """Nós de ``violations`` agrupados por criterio WCAG (camada de interpretacao).

    Junta ``RuleResult.tags`` com a tabela ``wcag_criteria`` (curadoria do
    sistema). As tags originais do axe-core permanecem intactas em RuleResult.
    """
    criteria = {c.axe_tag: c for c in session.scalars(select(WcagCriterion))}
    if not criteria:
        return []

    rows = session.execute(
        select(RuleResult.tags, RuleResult.nodes_count, RuleResult.rule_id)
        .join(SiteEvaluation, SiteEvaluation.id == RuleResult.site_evaluation_id)
        .where(
            _in_run(session, run_id),
            _success_filter(),
            RuleResult.result_group == ResultGroup.VIOLATIONS,
        )
    ).all()

    acc: dict[str, dict] = {}
    for tags, nodes, rule_id in rows:
        for tag in tags or []:
            crit = criteria.get(tag)
            if crit is None:
                continue
            key = crit.success_criterion
            entry = acc.setdefault(
                key,
                {
                    "success_criterion": crit.success_criterion,
                    "level": crit.level,
                    "title": crit.title,
                    "nodes": 0,
                    "rules": set(),
                },
            )
            entry["nodes"] += int(nodes or 0)
            entry["rules"].add(rule_id)

    result = [
        {**e, "rules": sorted(e["rules"]), "rules_count": len(e["rules"])}
        for e in acc.values()
    ]
    result.sort(key=lambda e: e["nodes"], reverse=True)
    return result


def violations_per_site(session: Session, run_id: int) -> list[int]:
    """Numero de violations de cada avaliacao com sucesso (para analise de dispersao)."""
    rows = session.execute(
        select(SiteEvaluation.violations_count).where(
            _in_run(session, run_id), _success_filter()
        )
    ).scalars()
    return [int(v or 0) for v in rows]


def site_results(session: Session, run_id: int) -> dict[str, dict[str, int]]:
    """Contagens de cada avaliacao com sucesso, indexadas pelo slug do municipio."""
    rows = session.execute(
        select(
            Municipality.slug,
            SiteEvaluation.violations_count,
            SiteEvaluation.violation_nodes_count,
            SiteEvaluation.incomplete_count,
            SiteEvaluation.passes_count,
        )
        .join(Municipality, Municipality.id == SiteEvaluation.municipality_id)
        .where(_in_run(session, run_id), _success_filter())
    ).all()
    return {
        slug: {
            "violations": int(v or 0),
            "violation_nodes": int(n or 0),
            "incomplete": int(i or 0),
            "passes": int(p or 0),
        }
        for slug, v, n, i, p in rows
    }


def recompute_counts_from_raw(payload: dict) -> dict[str, int]:
    """Recalcula as contagens agregadas a partir do payload bruto do axe-core.

    Usado em teste de consistencia: garante que as metricas materializadas em
    SiteEvaluation podem ser reproduzidas a partir dos dados originais.
    """
    return {
        "violations": len(payload.get("violations", [])),
        "incomplete": len(payload.get("incomplete", [])),
        "passes": len(payload.get("passes", [])),
        "inapplicable": len(payload.get("inapplicable", [])),
        "violation_nodes": sum(len(r.get("nodes", [])) for r in payload.get("violations", [])),
    }


__all__ = [
    "RunSummary",
    "run_summary",
    "violations_by_impact",
    "top_rules",
    "municipality_history",
    "compare_runs",
    "wcag_breakdown",
    "violations_per_site",
    "site_results",
    "final_evaluation_ids",
    "recompute_counts_from_raw",
]
