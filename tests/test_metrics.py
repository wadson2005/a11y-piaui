"""Metricas derivadas e consistencia com os dados brutos."""

from __future__ import annotations

from a11y_piaui.enums import RunTrigger, SiteEvaluationStatus
from a11y_piaui.metrics import (
    compare_runs,
    municipality_history,
    run_summary,
    top_rules,
    violations_by_impact,
    wcag_breakdown,
)
from a11y_piaui.metrics.queries import recompute_counts_from_raw
from a11y_piaui.persistence.repositories import EvaluationRepository


def _run_with(session, municipalities_payloads, trigger=RunTrigger.FULL):
    repo = EvaluationRepository(session)
    run = repo.create_run(trigger=trigger, total_targets=len(municipalities_payloads))
    for outcome in municipalities_payloads:
        repo.persist_outcome(run.id, outcome)
    from a11y_piaui.enums import EvaluationRunStatus

    repo.finish_run(run, EvaluationRunStatus.COMPLETED)
    session.commit()
    return run.id


def test_run_summary_agrega(session, make_municipality, outcome_factory, axe_payload):
    a = make_municipality("Teresina")
    b = make_municipality("Parnaiba")
    c = make_municipality("Picos")
    run_id = _run_with(
        session,
        [
            outcome_factory(a, axe_payload),
            outcome_factory(b, axe_payload),
            outcome_factory(c, None, status=SiteEvaluationStatus.DNS_ERROR, error_type="dns_error"),
        ],
    )
    s = run_summary(session, run_id)
    assert s.total_evaluations == 3
    assert s.successful == 2
    assert s.failed == 1
    assert s.total_violations == 6  # 3 regras * 2 sites com sucesso
    assert s.total_violation_nodes == 8  # 4 nós * 2 sites
    assert s.sites_with_violations == 2
    assert s.distinct_rules_violated == 3


def test_run_summary_split_por_confirmacao(session, make_municipality, outcome_factory,
                                           axe_payload):
    confirmed = make_municipality("Teresina", url="https://pmt.pi.gov.br", confirmed=True)
    auto = make_municipality("Parnaiba", url="https://parnaiba.pi.gov.br")
    run_id = _run_with(
        session, [outcome_factory(confirmed, axe_payload), outcome_factory(auto, axe_payload)]
    )
    s = run_summary(session, run_id)
    assert s.success_on_confirmed_url == 1
    assert s.success_on_auto_selected_url == 1


def test_violations_by_impact(session, make_municipality, outcome_factory, axe_payload):
    a = make_municipality("Teresina")
    run_id = _run_with(session, [outcome_factory(a, axe_payload)])
    impact = violations_by_impact(session, run_id)
    assert impact["critical"] == 2  # image-alt: 2 nós
    assert impact["serious"] == 2   # color-contrast (1) + link-name (1)
    assert list(impact.keys()) == ["minor", "moderate", "serious", "critical", "unknown"]


def test_top_rules_percentual_de_sites(session, make_municipality, outcome_factory, axe_payload):
    a = make_municipality("Teresina")
    b = make_municipality("Parnaiba")
    run_id = _run_with(session, [outcome_factory(a, axe_payload), outcome_factory(b, axe_payload)])
    rules = top_rules(session, run_id, limit=10)
    image_alt = next(r for r in rules if r["rule_id"] == "image-alt")
    assert image_alt["sites_affected"] == 2
    assert image_alt["pct_sites"] == 100.0
    assert image_alt["total_nodes"] == 4  # 2 nós * 2 sites


def test_metrica_recalculavel_a_partir_do_bruto(session, make_municipality, outcome_factory,
                                                axe_payload):
    a = make_municipality("Teresina")
    run_id = _run_with(session, [outcome_factory(a, axe_payload)])

    from a11y_piaui.db.models import RawAxeResult, SiteEvaluation
    from a11y_piaui.persistence.raw_store import RawResultStore

    ev = session.query(SiteEvaluation).filter_by(run_id=run_id).one()
    raw = session.query(RawAxeResult).filter_by(site_evaluation_id=ev.id).one()
    payload = RawResultStore.load(raw.payload_gzip, raw.file_path)
    recomputed = recompute_counts_from_raw(payload)

    assert recomputed["violations"] == ev.violations_count
    assert recomputed["incomplete"] == ev.incomplete_count
    assert recomputed["passes"] == ev.passes_count
    assert recomputed["violation_nodes"] == ev.violation_nodes_count


def test_compare_runs_detecta_melhora(session, make_municipality, outcome_factory, axe_payload):
    a = make_municipality("Teresina")
    run1 = _run_with(session, [outcome_factory(a, axe_payload)])

    lighter = dict(axe_payload)
    lighter["violations"] = axe_payload["violations"][:1]
    run2 = _run_with(session, [outcome_factory(a, lighter)])

    result = compare_runs(session, run1, run2)
    assert result["improved"] == 1
    assert result["worsened"] == 0
    assert result["changes"][0]["delta"] == -2


def test_municipality_history(session, make_municipality, outcome_factory, axe_payload):
    a = make_municipality("Teresina")
    _run_with(session, [outcome_factory(a, axe_payload)])
    _run_with(session, [outcome_factory(a, axe_payload)])
    history = municipality_history(session, "teresina")
    assert len(history) == 2
    assert all(h["violations"] == 3 for h in history)


def test_wcag_breakdown_usa_camada_de_interpretacao(session, make_municipality, outcome_factory,
                                                    axe_payload):
    a = make_municipality("Teresina")
    run_id = _run_with(session, [outcome_factory(a, axe_payload)])
    rows = wcag_breakdown(session, run_id)
    criteria = {r["success_criterion"] for r in rows}
    assert "1.1.1" in criteria  # image-alt -> wcag111
    assert "1.4.3" in criteria  # color-contrast -> wcag143
    sc_111 = next(r for r in rows if r["success_criterion"] == "1.1.1")
    assert sc_111["level"] == "A"
    assert sc_111["nodes"] == 2
