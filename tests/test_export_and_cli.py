"""Exportação de resultados e smoke test da CLI."""

from __future__ import annotations

import csv

from typer.testing import CliRunner

from a11y_piaui.cli.main import app
from a11y_piaui.enums import RunTrigger, SiteEvaluationStatus
from a11y_piaui.persistence.export import export_run_results
from a11y_piaui.persistence.repositories import EvaluationRepository

runner = CliRunner()


def _seed_run(session, make_municipality, outcome_factory, axe_payload):
    a = make_municipality("Teresina")
    b = make_municipality("Parnaiba")
    repo = EvaluationRepository(session)
    run = repo.create_run(trigger=RunTrigger.FULL, total_targets=2)
    repo.persist_outcome(run.id, outcome_factory(a, axe_payload))
    repo.persist_outcome(
        run.id, outcome_factory(b, None, status=SiteEvaluationStatus.TIMEOUT, error_type="timeout")
    )
    from a11y_piaui.enums import EvaluationRunStatus

    repo.finish_run(run, EvaluationRunStatus.COMPLETED)
    session.commit()
    return run.id


def test_export_csv(session, make_municipality, outcome_factory, axe_payload, tmp_path):
    run_id = _seed_run(session, make_municipality, outcome_factory, axe_payload)
    paths = export_run_results(session, run_id, out_dir=tmp_path, fmt="csv")
    assert len(paths) == 3  # avaliações, regras e presença digital
    eval_csv = next(p for p in paths if "evaluations" in p.name)
    rows = list(csv.DictReader(eval_csv.open(encoding="utf-8")))
    assert len(rows) == 2
    teresina = next(r for r in rows if r["municipio"] == "Teresina")
    assert teresina["violations_count"] == "3"
    assert teresina["status"] == "success"

    rule_csv = next(p for p in paths if "rules" in p.name)
    rule_rows = list(csv.DictReader(rule_csv.open(encoding="utf-8")))
    assert any(r["rule_id"] == "image-alt" and "wcag111" in r["tags"] for r in rule_rows)


def test_export_json(session, make_municipality, outcome_factory, axe_payload, tmp_path):
    run_id = _seed_run(session, make_municipality, outcome_factory, axe_payload)
    paths = export_run_results(session, run_id, out_dir=tmp_path, fmt="json")
    assert all(p.suffix == ".json" and p.stat().st_size > 0 for p in paths)


def test_cli_status_sem_execucao(session):
    result = runner.invoke(app, ["status"])
    assert result.exit_code == 0
    assert "nenhuma execucao" in result.stdout.lower()


def test_cli_metrics_summary(session, make_municipality, outcome_factory, axe_payload):
    run_id = _seed_run(session, make_municipality, outcome_factory, axe_payload)
    result = runner.invoke(app, ["metrics", "summary", str(run_id)])
    assert result.exit_code == 0
    assert "Resumo da execucao" in result.stdout
    assert "avaliacao automatizada" in result.stdout.lower()


def test_cli_metrics_sem_id_ignora_repescagem(session, make_municipality, outcome_factory,
                                              axe_payload):
    run_id = _seed_run(session, make_municipality, outcome_factory, axe_payload)
    repo = EvaluationRepository(session)
    retry = repo.create_run(trigger=RunTrigger.RETRY_FAILED, total_targets=0,
                            parent_run_id=run_id)
    session.commit()
    result = runner.invoke(app, ["metrics", "summary"])
    assert result.exit_code == 0
    assert f"execucao #{run_id}" in result.stdout
    assert f"execucao #{retry.id}" not in result.stdout


def test_cli_help():
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    for cmd in ("discovery", "evaluate", "metrics", "status", "export"):
        assert cmd in result.stdout


def test_cli_evaluate_exclude(session, make_municipality, outcome_factory, axe_payload):
    run_id = _seed_run(session, make_municipality, outcome_factory, axe_payload)
    sem_motivo = runner.invoke(app, ["evaluate", "exclude", str(run_id), "teresina"])
    assert sem_motivo.exit_code != 0

    result = runner.invoke(
        app, ["evaluate", "exclude", str(run_id), "teresina", "--motivo", "pagina de erro"]
    )
    assert result.exit_code == 0, result.stdout
    assert "excluida das metricas" in result.stdout

    falha = runner.invoke(app, ["evaluate", "exclude", str(run_id), "parnaiba", "--motivo", "x"])
    assert falha.exit_code == 1
    assert "so avaliacoes com sucesso" in falha.stdout

    desfeito = runner.invoke(app, ["evaluate", "exclude", str(run_id), "teresina", "--desfazer"])
    assert desfeito.exit_code == 0
    assert "reincluida" in desfeito.stdout
