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
from a11y_piaui.metrics.queries import (
    final_evaluation_ids,
    recompute_counts_from_raw,
    violations_per_site,
)
from a11y_piaui.persistence.repositories import EvaluationRepository


def _run_with(session, municipalities_payloads, trigger=RunTrigger.FULL, parent_run_id=None):
    repo = EvaluationRepository(session)
    run = repo.create_run(
        trigger=trigger, total_targets=len(municipalities_payloads), parent_run_id=parent_run_id
    )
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


# --- repescagens entram na execucao principal --------------------------------
def _run_com_repescagem(session, make_municipality, outcome_factory, axe_payload,
                        confirmed=False):
    def mun(name):
        url = f"https://{name.lower()}.pi.gov.br" if confirmed else None
        return make_municipality(name, url=url, confirmed=confirmed)

    a = mun("Teresina")
    b = mun("Parnaiba")
    base = _run_with(
        session,
        [
            outcome_factory(a, axe_payload),
            outcome_factory(b, None, status=SiteEvaluationStatus.DNS_ERROR, error_type="dns_error"),
        ],
    )
    retry = _run_with(
        session, [outcome_factory(b, axe_payload)],
        trigger=RunTrigger.RETRY_FAILED, parent_run_id=base,
    )
    return base, retry


def test_metricas_consolidam_repescagem(session, make_municipality, outcome_factory,
                                        axe_payload):
    base, retry = _run_com_repescagem(session, make_municipality, outcome_factory, axe_payload)
    s = run_summary(session, base)
    assert s.total_evaluations == 2  # 1 avaliacao final por municipio, nao 3
    assert s.successful == 2
    assert s.failed == 0
    assert s.total_violations == 6
    assert violations_by_impact(session, base)["critical"] == 4
    image_alt = next(r for r in top_rules(session, base) if r["rule_id"] == "image-alt")
    assert image_alt["sites_affected"] == 2
    assert image_alt["pct_sites"] == 100.0
    assert violations_per_site(session, base) == [3, 3]
    # mesmo payload nos 2 municipios: cada criterio tem o dobro dos nos da repescagem
    so_retry = {e["success_criterion"]: e["nodes"] for e in wcag_breakdown(session, retry)}
    assert so_retry
    assert {e["success_criterion"]: e["nodes"] for e in wcag_breakdown(session, base)} == {
        k: 2 * v for k, v in so_retry.items()
    }


def test_avaliacao_final_e_a_mais_recente(session, make_municipality, outcome_factory,
                                          axe_payload):
    base, retry = _run_com_repescagem(session, make_municipality, outcome_factory, axe_payload)
    ids = final_evaluation_ids(session, base)
    assert len(ids) == 2
    # a repescagem sozinha continua consultavel e nao enxerga a principal
    assert run_summary(session, retry).total_evaluations == 1


# --- exclusao manual ---------------------------------------------------------
def test_exclusao_manual_sai_das_metricas_e_vira_indisponivel(
    session, make_municipality, outcome_factory, axe_payload
):
    from a11y_piaui.enums import PresenceCategory
    from a11y_piaui.metrics.presence import presence_report

    base, retry = _run_com_repescagem(
        session, make_municipality, outcome_factory, axe_payload, confirmed=True
    )
    repo = EvaluationRepository(session)
    # Parnaiba teve sucesso na repescagem: e essa avaliacao final que e excluida
    ev = repo.set_manual_exclusion(base, "parnaiba", "  pagina de servico indisponivel ")
    session.commit()
    assert ev.run_id == retry
    assert ev.manual_exclusion_reason == "pagina de servico indisponivel"
    assert ev.manual_exclusion_at is not None

    s = run_summary(session, base)
    assert s.total_evaluations == 2
    assert s.successful == 1
    assert s.manually_excluded == 1
    assert s.failed == 0
    assert s.total_violations == 3
    assert s.sites_with_violations == 1
    assert violations_by_impact(session, base)["critical"] == 2
    image_alt = next(r for r in top_rules(session, base) if r["rule_id"] == "image-alt")
    assert image_alt["sites_affected"] == 1
    assert image_alt["pct_sites"] == 100.0  # denominador tambem perde o excluido
    assert violations_per_site(session, base) == [3]
    assert wcag_breakdown(session, retry) == []

    rows = {r["slug"]: r for r in presence_report(session, base).rows}
    assert rows["teresina"]["categoria"] == PresenceCategory.AVALIADO.value
    assert rows["parnaiba"]["categoria"] == PresenceCategory.INDISPONIVEL.value
    assert rows["parnaiba"]["exclusao_manual"] == "pagina de servico indisponivel"
    assert rows["teresina"]["exclusao_manual"] == ""


def test_exclusao_manual_pode_ser_desfeita(session, make_municipality, outcome_factory,
                                           axe_payload):
    base, _ = _run_com_repescagem(session, make_municipality, outcome_factory, axe_payload)
    repo = EvaluationRepository(session)
    repo.set_manual_exclusion(base, "teresina", "pagina de erro")
    ev = repo.set_manual_exclusion(base, "teresina", None)
    session.commit()
    assert ev.manual_exclusion_reason is None
    assert ev.manual_exclusion_at is None
    s = run_summary(session, base)
    assert (s.successful, s.manually_excluded) == (2, 0)


def test_exclusao_manual_recusa_casos_invalidos(session, make_municipality, outcome_factory,
                                                axe_payload):
    import pytest

    a = make_municipality("Teresina")
    b = make_municipality("Parnaiba")
    make_municipality("Picos")  # sem avaliacao
    run_id = _run_with(
        session,
        [
            outcome_factory(a, axe_payload),
            outcome_factory(b, None, status=SiteEvaluationStatus.DNS_ERROR, error_type="dns_error"),
        ],
    )
    repo = EvaluationRepository(session)
    with pytest.raises(ValueError, match="nao encontrado"):
        repo.set_manual_exclusion(run_id, "inexistente", "x")
    with pytest.raises(ValueError, match="nao foi avaliado"):
        repo.set_manual_exclusion(run_id, "picos", "x")
    with pytest.raises(ValueError, match="so avaliacoes com sucesso"):
        repo.set_manual_exclusion(run_id, "parnaiba", "x")
