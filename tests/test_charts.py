"""Geração das figuras do artigo (reporting/charts.py).

Não compara pixels -- confirma que cada função roda sobre dados reais do
banco (sem rede/navegador) e produz um PNG válido e não vazio.
"""

from __future__ import annotations

from a11y_piaui.enums import EvaluationRunStatus, RunTrigger, SiteEvaluationStatus
from a11y_piaui.persistence.repositories import EvaluationRepository
from a11y_piaui.reporting import charts


def _run_with(session, municipalities_payloads, trigger=RunTrigger.FULL):
    repo = EvaluationRepository(session)
    run = repo.create_run(trigger=trigger, total_targets=len(municipalities_payloads))
    for outcome in municipalities_payloads:
        repo.persist_outcome(run.id, outcome)
    repo.finish_run(run, EvaluationRunStatus.COMPLETED)
    session.commit()
    return run.id


def _seed(session, make_municipality, outcome_factory, axe_payload):
    a = make_municipality("Teresina")
    b = make_municipality("Parnaiba")
    c = make_municipality("Picos")
    return _run_with(
        session,
        [
            outcome_factory(a, axe_payload),
            outcome_factory(b, axe_payload),
            outcome_factory(c, None, status=SiteEvaluationStatus.DNS_ERROR, error_type="dns_error"),
        ],
    )


def _is_valid_png(path) -> bool:
    if not path.exists() or path.stat().st_size == 0:
        return False
    return path.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"


def test_plot_severity_distribution(session, make_municipality, outcome_factory, axe_payload,
                                     tmp_path):
    run_id = _seed(session, make_municipality, outcome_factory, axe_payload)
    out = charts.plot_severity_distribution(session, run_id, tmp_path / "sev.png")
    assert _is_valid_png(out)


def test_plot_top_rules(session, make_municipality, outcome_factory, axe_payload, tmp_path):
    run_id = _seed(session, make_municipality, outcome_factory, axe_payload)
    out = charts.plot_top_rules(session, run_id, tmp_path / "rules.png", limit=5)
    assert _is_valid_png(out)


def test_plot_wcag_breakdown(session, make_municipality, outcome_factory, axe_payload, tmp_path):
    run_id = _seed(session, make_municipality, outcome_factory, axe_payload)
    out = charts.plot_wcag_breakdown(session, run_id, tmp_path / "wcag.png")
    assert _is_valid_png(out)


def test_plot_presence(session, make_municipality, outcome_factory, axe_payload, tmp_path):
    run_id = _seed(session, make_municipality, outcome_factory, axe_payload)
    out = charts.plot_presence(session, run_id, tmp_path / "presenca.png")
    assert _is_valid_png(out)


def test_plot_violations_histogram(session, make_municipality, outcome_factory, axe_payload,
                                    tmp_path):
    run_id = _seed(session, make_municipality, outcome_factory, axe_payload)
    out = charts.plot_violations_histogram(session, run_id, tmp_path / "dispersao.png")
    assert _is_valid_png(out)


def test_plot_violations_histogram_sem_sucessos_nao_quebra(
    session, make_municipality, outcome_factory, tmp_path
):
    """Nenhuma avaliação com sucesso ainda (dataset incompleto) -- não pode estourar."""
    a = make_municipality("Teresina")
    run_id = _run_with(
        session,
        [outcome_factory(a, None, status=SiteEvaluationStatus.TIMEOUT, error_type="timeout")],
    )
    out = charts.plot_violations_histogram(session, run_id, tmp_path / "vazio.png")
    assert _is_valid_png(out)


def test_generate_all_produz_cinco_figuras(session, make_municipality, outcome_factory,
                                            axe_payload, tmp_path):
    run_id = _seed(session, make_municipality, outcome_factory, axe_payload)
    paths = charts.generate_all(session, run_id, tmp_path)
    assert len(paths) == 5
    assert all(_is_valid_png(p) for p in paths)


def test_integer_counts_inclui_valores_sem_ocorrencia():
    xs, freqs = charts._integer_counts([0, 2, 2, 4])
    assert xs == [0, 1, 2, 3, 4]
    assert freqs == [1, 0, 2, 0, 1]
    assert charts._integer_counts([]) == ([], [])


def test_rotulos_das_figuras_em_portugues():
    assert charts._SEVERITY_LABELS["critical"] == "Crítico\n(critical)"
    assert charts._PRESENCE_LABELS["indisponivel"].startswith("Indisponível")
    assert charts.fmt_dec(95.9) == "95,9"
    assert charts.fmt_int(6544) == "6.544"
