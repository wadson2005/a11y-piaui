"""Persistencia: idempotência, histórico e integridade."""

from __future__ import annotations

from a11y_piaui.enums import (
    CollectionStatus,
    RunTrigger,
    SiteEvaluationStatus,
)
from a11y_piaui.persistence.raw_store import RawResultStore
from a11y_piaui.persistence.repositories import EvaluationRepository, MunicipalityRepository


def test_upsert_ibge_idempotente(session):
    repo = MunicipalityRepository(session)
    repo.upsert_from_ibge(ibge_code=2211001, name="Teresina", slug="teresina")
    repo.upsert_from_ibge(ibge_code=2211001, name="Teresina (atualizado)", slug="teresina")
    session.commit()
    assert repo.count() == 1
    assert repo.get_by_slug("teresina").name == "Teresina (atualizado)"
    assert repo.get_by_slug("teresina").site is not None


def test_raw_result_store_sanitiza_objeto_nao_serializavel():
    """Reproduz o payload que o axe-core gera quando uma regra lança erro
    interno: um no de 'incomplete' com um objeto Error embutido, que o
    Playwright repassa como objeto Python não serializável via json.dumps.
    Antes da correção, isso derrubava a persistência inteira (sem registrar
    nem sucesso nem falha para o município)."""

    class FakeJsError:
        def __repr__(self) -> str:
            return "Error: alguma falha interna da regra do axe-core"

    payload = {
        "violations": [],
        "incomplete": [{"id": "color-contrast", "nodes": [], "error": FakeJsError()}],
        "passes": [],
        "inapplicable": [],
    }

    store = RawResultStore()
    stored = store.store(payload, run_id=1, ibge_code=2200001)
    assert stored.payload_gzip is not None

    restored = RawResultStore.load(stored.payload_gzip, None)
    assert "Error: alguma falha interna" in restored["incomplete"][0]["error"]


def test_persist_outcome_grava_bruto_e_normalizado(session, make_municipality, outcome_factory,
                                                   axe_payload):
    municipality = make_municipality("Teresina")
    repo = EvaluationRepository(session)
    run = repo.create_run(trigger=RunTrigger.FULL, total_targets=1)
    outcome = outcome_factory(municipality, axe_payload)

    evaluation = repo.persist_outcome(run.id, outcome)
    session.commit()

    assert evaluation.violations_count == 3
    assert evaluation.incomplete_count == 1
    assert evaluation.violation_nodes_count == 4
    assert evaluation.raw_result is not None
    assert evaluation.raw_result.payload_bytes > 0

    restored = RawResultStore.load(
        evaluation.raw_result.payload_gzip, evaluation.raw_result.file_path
    )
    assert len(restored["violations"]) == 3

    groups = {r.result_group.value for r in evaluation.rule_results}
    assert {"violations", "incomplete", "passes", "inapplicable"} == groups
    image_alt = next(r for r in evaluation.rule_results if r.rule_id == "image-alt")
    assert image_alt.tags == ["cat.text-alternatives", "wcag2a", "wcag111", "section508", "ACT"]
    assert len(image_alt.nodes) == 2


def test_nova_execucao_nao_sobrescreve_anterior(session, make_municipality, outcome_factory,
                                                axe_payload):
    municipality = make_municipality("Teresina")
    repo = EvaluationRepository(session)

    run1 = repo.create_run(trigger=RunTrigger.FULL, total_targets=1)
    repo.persist_outcome(run1.id, outcome_factory(municipality, axe_payload))
    session.commit()

    reduced = {k: v for k, v in axe_payload.items()}
    reduced["violations"] = axe_payload["violations"][:1]
    run2 = repo.create_run(trigger=RunTrigger.FULL, total_targets=1)
    repo.persist_outcome(run2.id, outcome_factory(municipality, reduced))
    session.commit()

    from a11y_piaui.db.models import SiteEvaluation

    rows = session.query(SiteEvaluation).filter_by(municipality_id=municipality.id).all()
    assert len(rows) == 2
    by_run = {r.run_id: r.violations_count for r in rows}
    assert by_run[run1.id] == 3
    assert by_run[run2.id] == 1


def test_persist_no_mesmo_run_e_idempotente(session, make_municipality, outcome_factory,
                                            axe_payload):
    municipality = make_municipality("Teresina")
    repo = EvaluationRepository(session)
    run = repo.create_run(trigger=RunTrigger.RESUME, total_targets=1)

    repo.persist_outcome(run.id, outcome_factory(municipality, axe_payload))
    session.commit()
    repo.persist_outcome(run.id, outcome_factory(municipality, axe_payload))
    session.commit()

    from a11y_piaui.db.models import SiteEvaluation

    rows = session.query(SiteEvaluation).filter_by(run_id=run.id).all()
    assert len(rows) == 1


def test_catalogo_atualizado_apos_avaliacao(session, make_municipality, outcome_factory,
                                            axe_payload):
    municipality = make_municipality("Teresina")
    repo = EvaluationRepository(session)
    run = repo.create_run(trigger=RunTrigger.FULL, total_targets=1)
    repo.persist_outcome(run.id, outcome_factory(municipality, axe_payload))
    session.commit()
    session.refresh(municipality.site)
    assert municipality.site.collection_status == CollectionStatus.EVALUATED
    assert municipality.site.last_evaluated_at is not None


def test_finish_run_agrega_contagens(session, make_municipality, outcome_factory, axe_payload):
    ok = make_municipality("Teresina")
    fail = make_municipality("Parnaiba")
    repo = EvaluationRepository(session)
    run = repo.create_run(trigger=RunTrigger.FULL, total_targets=2)
    repo.persist_outcome(run.id, outcome_factory(ok, axe_payload))
    repo.persist_outcome(
        run.id,
        outcome_factory(fail, None, status=SiteEvaluationStatus.DNS_ERROR, error_type="dns_error"),
    )
    from a11y_piaui.enums import EvaluationRunStatus

    repo.finish_run(run, EvaluationRunStatus.COMPLETED)
    session.commit()
    assert run.completed_count == 1
    assert run.failed_count == 1


def test_snapshot_do_confirmation_status_na_avaliacao(
    session, make_municipality, outcome_factory, axe_payload
):
    from a11y_piaui.enums import ConfirmationStatus

    confirmed = make_municipality("Teresina", url="https://pmt.pi.gov.br", confirmed=True)
    auto = make_municipality("Parnaiba", url="https://parnaiba.pi.gov.br")  # AUTO_SELECTED
    repo = EvaluationRepository(session)
    run = repo.create_run(trigger=RunTrigger.FULL, total_targets=2)
    ev_conf = repo.persist_outcome(run.id, outcome_factory(confirmed, axe_payload))
    ev_auto = repo.persist_outcome(run.id, outcome_factory(auto, axe_payload))
    session.commit()
    assert ev_conf.site_confirmation_status == ConfirmationStatus.MANUALLY_CONFIRMED
    assert ev_auto.site_confirmation_status == ConfirmationStatus.AUTO_SELECTED


def test_targets_only_confirmed(session, make_municipality):
    make_municipality("Teresina", url="https://pmt.pi.gov.br", confirmed=True)
    make_municipality("Parnaiba", url="https://parnaiba.pi.gov.br")  # auto-selected
    make_municipality("Picos")  # sem URL
    repo = MunicipalityRepository(session)
    assert len(repo.targets_for_evaluation()) == 3
    confirmed_only = repo.targets_for_evaluation(only_confirmed=True)
    assert [t.slug for t in confirmed_only] == ["teresina"]


def test_failed_targets_from_run(session, make_municipality, outcome_factory, axe_payload):
    ok = make_municipality("Teresina")
    fail = make_municipality("Parnaiba")
    repo = EvaluationRepository(session)
    run = repo.create_run(trigger=RunTrigger.FULL, total_targets=2)
    repo.persist_outcome(run.id, outcome_factory(ok, axe_payload))
    repo.persist_outcome(
        run.id, outcome_factory(fail, None, status=SiteEvaluationStatus.TIMEOUT)
    )
    session.commit()
    assert repo.failed_targets_from_run(run.id) == [fail.id]
