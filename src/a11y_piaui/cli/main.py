"""CLI do pipeline: descoberta, avaliacao, status, metricas e exportacao.

Exemplos:
    a11y-piaui db upgrade
    a11y-piaui discovery ibge
    a11y-piaui discovery urls --limit 20
    a11y-piaui discovery review
    a11y-piaui discovery set-url teresina https://pmt.pi.gov.br
    a11y-piaui evaluate run --limit 5
    a11y-piaui evaluate resume 1
    a11y-piaui evaluate retry-failed 1
    a11y-piaui evaluate exclude 1 boqueirao-do-piaui --motivo "pagina de site em migracao"
    a11y-piaui status
    a11y-piaui metrics summary
    a11y-piaui metrics rules --limit 15
    a11y-piaui metrics compare 1 2
    a11y-piaui export run 1 --format csv
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import typer
from rich.console import Console
from rich.table import Table

from a11y_piaui.cli import db_ops
from a11y_piaui.cli.auditoria import auditoria_app
from a11y_piaui.config import get_settings
from a11y_piaui.db.base import session_scope
from a11y_piaui.enums import ResultGroup
from a11y_piaui.logging_conf import configure_logging, get_logger

app = typer.Typer(help=__doc__, no_args_is_help=True, add_completion=False)
db_app = typer.Typer(help="Migracoes e bootstrap do banco.", no_args_is_help=True)
discovery_app = typer.Typer(
    help="Catalogo de municipios e descoberta de URLs.", no_args_is_help=True
)
evaluate_app = typer.Typer(help="Execucao da avaliacao de acessibilidade.", no_args_is_help=True)
metrics_app = typer.Typer(help="Metricas e analises.", no_args_is_help=True)
export_app = typer.Typer(help="Exportacao de resultados.", no_args_is_help=True)
app.add_typer(db_app, name="db")
app.add_typer(discovery_app, name="discovery")
app.add_typer(evaluate_app, name="evaluate")
app.add_typer(metrics_app, name="metrics")
app.add_typer(export_app, name="export")
app.add_typer(auditoria_app, name="auditoria")

console = Console()
logger = get_logger("a11y_piaui.cli")


@app.callback()
def _bootstrap(
    banco: Path | None = typer.Option(
        None,
        "--banco",
        help="Arquivo SQLite a usar neste comando (sobrescreve DATABASE_URL).",
    ),
) -> None:
    if banco is not None:
        db_ops.usar_banco(banco)
    configure_logging()


# ---------------------------------------------------------------------------
# db
# ---------------------------------------------------------------------------
@db_app.command("upgrade")
def db_upgrade(revision: str = typer.Argument("head")) -> None:
    """Aplica as migracoes ate a revisao indicada (default: head)."""
    db_ops.upgrade(revision)
    db_ops.seed_reference_data()
    console.print("[green]banco atualizado e dados de referencia carregados.[/green]")


@db_app.command("init-dev")
def db_init_dev() -> None:
    """Bootstrap sem Alembic (apenas desenvolvimento)."""
    db_ops.create_all_dev()
    db_ops.seed_reference_data()
    console.print("[green]schema criado (dev).[/green]")


@db_app.command("current")
def db_current() -> None:
    db_ops.current()


# ---------------------------------------------------------------------------
# discovery
# ---------------------------------------------------------------------------
@discovery_app.command("ibge")
def discovery_ibge() -> None:
    """Carrega/atualiza os municipios do Piaui a partir da API do IBGE."""
    from a11y_piaui.discovery.service import sync_ibge

    with session_scope() as session:
        result = sync_ibge(session)
    console.print(
        f"[green]IBGE:[/green] {result.created} novos, {result.updated} atualizados, "
        f"{result.total} no total."
    )


@discovery_app.command("urls")
def discovery_urls(
    limit: int | None = typer.Option(None, help="Processa apenas os N primeiros municipios."),
    municipio: list[str] = typer.Option(
        None, "--municipio", "-m",
        help="Slug de um municipio (repetivel: -m a -m b). Implica reprocessamento.",
    ),
    all_: bool = typer.Option(False, "--all", help="Reprocessa tambem os ja auto-selecionados."),
    no_search: bool = typer.Option(False, "--no-search", help="Desliga a busca (so heuristica)."),
) -> None:
    """Descobre e valida URLs oficiais (heuristica + busca + validacao + score)."""
    from a11y_piaui.discovery.service import discover_urls

    slugs = list(municipio) if municipio else None
    # slugs explicitos => sempre reprocessa (senao 'only_missing' os pularia)
    force_reprocess = all_ or bool(slugs)
    with session_scope() as session:
        if limit and not slugs:
            from sqlalchemy import select

            from a11y_piaui.db.models import Municipality

            slugs = list(
                session.scalars(
                    select(Municipality.slug).order_by(Municipality.name).limit(limit)
                )
            )
        result = discover_urls(
            session,
            only_slugs=slugs,
            only_missing=not force_reprocess,
            use_search=not no_search,
            commit_each=True,  # persistencia incremental -> retomavel
        )
    console.print(
        f"[green]descoberta:[/green] {result.processed} processados | "
        f"{result.auto_selected} auto-selecionados (nao confirmados) | "
        f"{result.needs_review} p/ revisao manual | {result.unresolved} sem candidata"
    )
    console.print(
        "[dim]auto-selecionado = melhor candidata acima do limiar de score. "
        "NAO e confirmacao oficial. Use 'discovery set-url' apos revisao.[/dim]"
    )


@discovery_app.command("review")
def discovery_review(
    as_json: bool = typer.Option(False, "--json", help="Saida em JSON."),
    include_auto: bool = typer.Option(
        False, "--include-auto-selected",
        help="Inclui tambem os auto-selecionados (pendentes de confirmacao).",
    ),
) -> None:
    """Lista municipios cuja URL ainda nao foi confirmada por uma pessoa."""
    from a11y_piaui.discovery.service import list_for_review

    with session_scope() as session:
        rows = list_for_review(session, include_auto_selected=include_auto)
    if as_json:
        console.print_json(json.dumps(rows, ensure_ascii=False))
        return
    table = Table(title=f"Pendentes de confirmacao manual ({len(rows)})")
    for col in ("slug", "municipio", "url", "score", "validacao", "confirmacao"):
        table.add_column(col)
    for r in rows:
        table.add_row(
            r["slug"], r["municipio"], r["url"] or "-",
            f"{r['discovery_score']:.2f}" if r["discovery_score"] is not None else "-",
            r["validation_status"], r["confirmation_status"],
        )
    console.print(table)


@discovery_app.command("set-url")
def discovery_set_url(
    municipio: str = typer.Argument(..., help="Slug do municipio."),
    url: str = typer.Argument(..., help="URL oficial confirmada."),
    note: str | None = typer.Option(
        None, help="Fonte da confirmacao (ex.: 'portal gov.br', 'contato prefeitura')."
    ),
) -> None:
    """Confirma manualmente a URL oficial de um municipio (registra fonte e data)."""
    from a11y_piaui.discovery.service import set_manual_url

    with session_scope() as session:
        set_manual_url(session, municipio, url, note=note)
    console.print(f"[green]confirmado[/green] {municipio} -> {url}")


@discovery_app.command("reject-url")
def discovery_reject_url(
    municipio: str = typer.Argument(..., help="Slug do municipio."),
    url: str = typer.Argument(..., help="URL candidata a rejeitar."),
    note: str | None = typer.Option(None, help="Motivo da rejeicao."),
) -> None:
    """Marca uma URL candidata como nao-oficial (rejeitada). Registrado."""
    from a11y_piaui.discovery.service import reject_url

    with session_scope() as session:
        reject_url(session, municipio, url, note=note)
    console.print(f"[yellow]rejeitada[/yellow] {municipio} -> {url}")


@discovery_app.command("confirm-auto")
def discovery_confirm_auto(
    min_score: float = typer.Option(
        0.8, "--min-score", help="Confirma auto-selecionados com discovery_score >= este valor."
    ),
    source: str = typer.Option(
        "confirmacao em lote (discovery_score)",
        help="Registrado em confirmation_source para auditabilidade.",
    ),
) -> None:
    """Confirma em lote URLs auto-selecionadas de alto score (sem revisao individual).

    Reservado aos casos de alta confianca (nome do municipio no dominio +
    .pi.gov.br + validacao HTTP). Casos duvidosos continuam exigindo
    'discovery set-url' apos conferencia manual (ver 'discovery review').
    """
    from a11y_piaui.discovery.service import confirm_auto_selected

    with session_scope() as session:
        confirmed = confirm_auto_selected(session, min_score=min_score, source=source)
    console.print(f"[green]{len(confirmed)}[/green] URLs confirmadas (score >= {min_score:.2f}).")


@discovery_app.command("import-seed")
def discovery_import_seed(csv_path: Path = typer.Argument(..., exists=True)) -> None:
    """Importa URLs manuais de um CSV (colunas: slug|ibge_code, url, [source])."""
    from a11y_piaui.discovery.service import import_seed

    with session_scope() as session:
        applied = import_seed(session, csv_path)
    console.print(f"[green]{applied}[/green] URLs manuais importadas.")


@discovery_app.command("export-catalog")
def discovery_export_catalog(
    out: Path = typer.Option(Path("exports/catalogo_municipios.csv")),
) -> None:
    """Exporta o catalogo atual (municipio, URL, status) para CSV."""
    from a11y_piaui.discovery.service import export_catalog

    with session_scope() as session:
        total = export_catalog(session, out)
    console.print(f"[green]{total}[/green] municipios exportados -> {out}")


@discovery_app.command("audit-urls")
def discovery_audit_urls(
    out: Path = typer.Option(Path("exports/auditoria_urls.csv")),
    host_interval: float = typer.Option(
        10.0, help="Segundos entre requisicoes ao mesmo servidor (IP)."
    ),
) -> None:
    """Triagem das URLs do catalogo por risco, para conferencia humana (nao altera nada)."""
    from a11y_piaui.discovery.url_audit import Risk, audit_catalog, write_csv

    with session_scope() as session:
        rows = audit_catalog(session, host_interval_s=host_interval)
    write_csv(rows, out)
    table = Table(title=f"Auditoria das URLs ({len(rows)} municipios)")
    table.add_column("risco")
    table.add_column("municipios", justify="right")
    for level in sorted(Risk, reverse=True):
        table.add_row(level.name, str(sum(1 for r in rows if r.risk is level)))
    console.print(table)
    console.print(f"[green]->[/green] {out}")


# ---------------------------------------------------------------------------
# evaluate
# ---------------------------------------------------------------------------
@evaluate_app.command("run")
def evaluate_run(
    limit: int | None = typer.Option(None, help="Avalia apenas os N primeiros municipios."),
    municipio: str | None = typer.Option(None, help="Avalia um municipio especifico (slug)."),
    concurrency: int | None = typer.Option(None, help="Sobrescreve CRAWLER_CONCURRENCY."),
    label: str | None = typer.Option(None, help="Rotulo da execucao."),
    only_confirmed: bool = typer.Option(
        False, "--only-confirmed",
        help="Restringe a URLs confirmadas manualmente (passada oficial estrita).",
    ),
) -> None:
    """Executa uma nova avaliacao (cria uma EvaluationRun; nao sobrescreve historico)."""
    _maybe_override_concurrency(concurrency)
    from a11y_piaui.evaluation.service import EvaluationService

    slugs = [municipio] if municipio else None
    service = EvaluationService()
    report = asyncio.run(
        service.run_full(
            only_slugs=slugs, limit=limit, label=label, only_confirmed=only_confirmed
        )
    )
    _print_run_report(report)


@evaluate_app.command("resume")
def evaluate_resume(run_id: int = typer.Argument(...)) -> None:
    """Retoma uma execucao interrompida (avalia apenas os municipios pendentes)."""
    from a11y_piaui.evaluation.service import EvaluationService

    report = asyncio.run(EvaluationService().resume(run_id))
    _print_run_report(report)


@evaluate_app.command("retry-failed")
def evaluate_retry_failed(
    run_id: int = typer.Argument(...),
    label: str | None = typer.Option(None),
) -> None:
    """Cria nova execucao reavaliando apenas os municipios que falharam na indicada."""
    from a11y_piaui.evaluation.service import EvaluationService

    report = asyncio.run(EvaluationService().retry_failed(run_id, label=label))
    _print_run_report(report)


@evaluate_app.command("exclude")
def evaluate_exclude(
    run_id: int = typer.Argument(..., help="Execucao principal (repescagens incluidas)."),
    slug: str = typer.Argument(...),
    motivo: str | None = typer.Option(
        None, help="O que a verificacao manual constatou (obrigatorio, salvo --desfazer)."
    ),
    desfazer: bool = typer.Option(False, "--desfazer", help="Remove a exclusao."),
) -> None:
    """Exclui das metricas uma pagina que nao e o portal (verificacao manual, ADR-023)."""
    from a11y_piaui.persistence.repositories import EvaluationRepository

    if not desfazer and not (motivo and motivo.strip()):
        raise typer.BadParameter("informe --motivo (ou use --desfazer).")
    try:
        with session_scope() as session:
            ev = EvaluationRepository(session).set_manual_exclusion(
                run_id, slug, None if desfazer else motivo
            )
            ev_id, ev_run = ev.id, ev.run_id
    except ValueError as exc:
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from exc
    action = "reincluida" if desfazer else "excluida das metricas"
    console.print(f"[green]{slug}[/green]: avaliacao {ev_id} (execucao {ev_run}) {action}")


# ---------------------------------------------------------------------------
# status
# ---------------------------------------------------------------------------
@app.command("status")
def status(run_id: int | None = typer.Option(None, help="Execucao especifica.")) -> None:
    """Resumo do catalogo e da ultima execucao (ou da indicada)."""
    from sqlalchemy import func, select

    from a11y_piaui.db.models import EvaluationRun, Municipality, MunicipalitySite, SiteEvaluation
    from a11y_piaui.enums import CollectionStatus, ConfirmationStatus

    with session_scope() as session:
        total_mun = session.scalar(select(func.count()).select_from(Municipality)) or 0
        by_status = dict(
            session.execute(
                select(MunicipalitySite.collection_status, func.count()).group_by(
                    MunicipalitySite.collection_status
                )
            ).all()
        )
        by_confirmation = dict(
            session.execute(
                select(MunicipalitySite.confirmation_status, func.count()).group_by(
                    MunicipalitySite.confirmation_status
                )
            ).all()
        )
        run = (
            session.get(EvaluationRun, run_id)
            if run_id
            else session.scalars(
                select(EvaluationRun).order_by(EvaluationRun.id.desc()).limit(1)
            ).first()
        )

        cat = Table(title="Catalogo de municipios")
        cat.add_column("situacao")
        cat.add_column("qtd", justify="right")
        cat.add_row("total", str(total_mun))
        for st in CollectionStatus:
            cat.add_row(st.value, str(by_status.get(st, 0)))
        console.print(cat)

        conf = Table(title="Confirmacao de URL (eixo independente do score)")
        conf.add_column("confirmation_status")
        conf.add_column("qtd", justify="right")
        for st in ConfirmationStatus:
            conf.add_row(st.value, str(by_confirmation.get(st, 0)))
        console.print(conf)

        if run is None:
            console.print("[yellow]nenhuma execucao registrada.[/yellow]")
            return

        done = session.scalar(
            select(func.count()).select_from(SiteEvaluation).where(SiteEvaluation.run_id == run.id)
        ) or 0
        info = Table(title=f"Execucao #{run.id} ({run.trigger.value})")
        info.add_column("campo")
        info.add_column("valor")
        info.add_row("status", run.status.value)
        info.add_row("iniciada", run.started_at.isoformat())
        info.add_row("encerrada", run.finished_at.isoformat() if run.finished_at else "-")
        info.add_row("alvos", str(run.total_targets))
        info.add_row("avaliados", str(done))
        info.add_row("sucesso", str(run.completed_count))
        info.add_row("falhas", str(run.failed_count))
        info.add_row("pulados", str(run.skipped_count))
        info.add_row("axe-core", str(run.tool_versions.get("axe_core", "?")))
        console.print(info)


# ---------------------------------------------------------------------------
# metrics
# ---------------------------------------------------------------------------
def _resolve_run_id(session, run_id: int | None) -> int:  # noqa: ANN001
    from sqlalchemy import select

    from a11y_piaui.db.models import EvaluationRun

    if run_id is not None:
        return run_id
    # repescagens entram na execucao principal (metrics.queries._in_run)
    latest = session.scalars(
        select(EvaluationRun)
        .where(EvaluationRun.parent_run_id.is_(None))
        .order_by(EvaluationRun.id.desc())
        .limit(1)
    ).first()
    if latest is None:
        raise typer.BadParameter("nenhuma execucao encontrada; rode 'evaluate run' antes.")
    return latest.id


@metrics_app.command("summary")
def metrics_summary(run_id: int | None = typer.Argument(None)) -> None:
    """Resumo agregado de uma execucao."""
    from a11y_piaui.metrics import run_summary, violations_by_impact

    with session_scope() as session:
        rid = _resolve_run_id(session, run_id)
        s = run_summary(session, rid)
        impact = violations_by_impact(session, rid)

    table = Table(title=f"Resumo da execucao #{s.run_id} (avaliacao automatizada)")
    table.add_column("metrica")
    table.add_column("valor", justify="right")
    table.add_row("avaliacoes", str(s.total_evaluations))
    table.add_row("  com sucesso", str(s.successful))
    table.add_row("    sobre URL confirmada manualmente", str(s.success_on_confirmed_url))
    table.add_row("    sobre URL auto-selecionada", str(s.success_on_auto_selected_url))
    table.add_row("  excluidas na verificacao manual", str(s.manually_excluded))
    table.add_row("  com falha", str(s.failed))
    table.add_row("  sem URL", str(s.skipped_no_url))
    table.add_row("  sem presenca digital", str(s.no_digital_presence))
    table.add_row("sites com >=1 violation", str(s.sites_with_violations))
    table.add_row("total de violations (regras)", str(s.total_violations))
    table.add_row("total de nos em violations", str(s.total_violation_nodes))
    table.add_row("total de incomplete (risco)", str(s.total_incomplete))
    table.add_row("total de passes", str(s.total_passes))
    table.add_row("regras distintas violadas", str(s.distinct_rules_violated))
    table.add_row(
        "duracao media (ms)", f"{s.avg_duration_ms:.0f}" if s.avg_duration_ms else "-"
    )
    console.print(table)

    imp = Table(title="Nos afetados por severidade (violations)")
    imp.add_column("impacto")
    imp.add_column("nos", justify="right")
    for k, v in impact.items():
        imp.add_row(k, str(v))
    console.print(imp)
    console.print(
        "[dim]Nota: resultados de avaliacao automatizada (axe-core). Nao representam "
        "conformidade formal WCAG nem 'percentual de acessibilidade'.[/dim]"
    )


@metrics_app.command("presenca")
def metrics_presenca(
    run_id: int | None = typer.Argument(None, help="Execucao principal (repescagens incluidas)."),
    detalhes: bool = typer.Option(False, "--detalhes", help="Lista municipio a municipio."),
) -> None:
    """Classifica os municipios em: avaliado / sem site / indisponivel / bloqueio."""
    from a11y_piaui.metrics import presence_report

    with session_scope() as session:
        rid = _resolve_run_id(session, run_id)
        rep = presence_report(session, rid)

    labels = {
        "avaliado": "(a) portal avaliado",
        "sem_site_identificado": "(b) sem portal identificado",
        "indisponivel": "(c) indisponivel (2 tentativas em dias distintos ou exclusao manual)",
        "bloqueio_acesso_automatizado": "(d) bloqueio ao acesso automatizado",
        "indisponivel_aguarda_2a_tentativa": "pendente: falhou 1x, rodar retry-failed outro dia",
        "url_pendente_de_revisao": "pendente: URL nao confirmada (discovery review)",
        "erro_da_ferramenta": "pendente: erro da ferramenta (reexecutar)",
        "nao_avaliado_na_execucao": "pendente: nao avaliado nesta execucao",
    }
    total = len(rep.rows)
    retries = rep.run_ids[1:] or "-"
    table = Table(title=f"Presenca digital - execucao #{rid} (repescagens: {retries})")
    table.add_column("categoria")
    table.add_column("municipios", justify="right")
    table.add_column("%", justify="right")
    for key, n in rep.counts.items():
        if n or not key.startswith(("indisponivel_", "url_", "erro_", "nao_")):
            pct = f"{100 * n / total:.1f}" if total else "0.0"
            table.add_row(labels.get(key, key), str(n), pct)
    table.add_row("[dim]total[/dim]", str(total), "100.0")
    console.print(table)
    console.print(f"portais avaliados com certificado SSL invalido: {rep.ssl_invalid_count}")
    if rep.pending:
        console.print(
            f"[yellow]{rep.pending} municipio(s) em situacao pendente: resolva antes da "
            "analise final.[/yellow]"
        )
    if rep.counts.get("bloqueio_acesso_automatizado"):
        console.print(
            "[yellow]Bloqueios: confira cada caso em navegador comum e registre.[/yellow]"
        )
    if detalhes:
        det = Table(title="Detalhe por municipio")
        for col in ("municipio", "categoria", "status final", "http", "ssl inv.", "aval.",
                    "dias c/ falha", "exclusao manual"):
            det.add_column(col)
        for r in rep.rows:
            det.add_row(
                r["municipio"], r["categoria"], r["status_final"] or "-",
                str(r["http_status"] or "-"), "sim" if r["ssl_invalid"] else "",
                str(r["avaliacoes"]), str(r["dias_distintos_com_falha"]),
                r["exclusao_manual"],
            )
        console.print(det)


@metrics_app.command("rules")
def metrics_rules(
    run_id: int | None = typer.Argument(None),
    group: str = typer.Option("violations", help="violations|incomplete|passes|inapplicable"),
    limit: int = typer.Option(20),
) -> None:
    """Regras mais recorrentes (sites afetados e % de sites)."""
    from a11y_piaui.metrics import top_rules

    with session_scope() as session:
        rid = _resolve_run_id(session, run_id)
        rows = top_rules(session, rid, group=ResultGroup(group), limit=limit)

    table = Table(title=f"Top regras ({group}) - execucao #{rid}")
    for col in ("regra", "impacto", "sites", "% sites", "nos"):
        table.add_column(col)
    for r in rows:
        table.add_row(
            r["rule_id"], r["impact"] or "-", str(r["sites_affected"]),
            f"{r['pct_sites']:.1f}%", str(r["total_nodes"]),
        )
    console.print(table)


@metrics_app.command("municipio")
def metrics_municipio(slug: str = typer.Argument(...)) -> None:
    """Historico das contagens de um municipio ao longo das execucoes."""
    from a11y_piaui.metrics import municipality_history

    with session_scope() as session:
        rows = municipality_history(session, slug)
    if not rows:
        console.print(f"[yellow]sem avaliacoes para '{slug}'.[/yellow]")
        return
    table = Table(title=f"Historico - {slug}")
    for col in ("run", "data", "status", "violations", "incomplete", "passes"):
        table.add_column(col)
    for r in rows:
        table.add_row(
            str(r["run_id"]), r["date"][:19], r["status"],
            str(r["violations"]), str(r["incomplete"]), str(r["passes"]),
        )
    console.print(table)


@metrics_app.command("compare")
def metrics_compare(
    base_run: int = typer.Argument(...), target_run: int = typer.Argument(...)
) -> None:
    """Compara duas execucoes (delta de violations por municipio)."""
    from a11y_piaui.metrics import compare_runs

    with session_scope() as session:
        result = compare_runs(session, base_run, target_run)
    console.print(
        f"execucao {base_run} -> {target_run}: "
        f"[green]{result['improved']} melhoraram[/green], "
        f"[red]{result['worsened']} pioraram[/red]"
    )
    table = Table(title="Mudancas")
    for col in ("municipio", "base", "target", "delta"):
        table.add_column(col)
    for c in result["changes"][:60]:
        table.add_row(
            c["municipio"] or "-", str(c["base"]), str(c["target"]),
            "" if c["delta"] is None else f"{c['delta']:+d}",
        )
    console.print(table)


@metrics_app.command("wcag")
def metrics_wcag(run_id: int | None = typer.Argument(None)) -> None:
    """Violations agrupadas por criterio WCAG (camada de interpretacao do sistema)."""
    from a11y_piaui.metrics import wcag_breakdown

    with session_scope() as session:
        rid = _resolve_run_id(session, run_id)
        rows = wcag_breakdown(session, rid)
    if not rows:
        console.print(
            "[yellow]sem dados WCAG (rode 'db upgrade' para carregar o mapeamento).[/yellow]"
        )
        return
    table = Table(title=f"Violations por criterio WCAG - execucao #{rid} (interpretacao)")
    for col in ("criterio", "nivel", "titulo", "nos", "regras"):
        table.add_column(col)
    for r in rows:
        table.add_row(
            r["success_criterion"], r["level"], r["title"],
            str(r["nodes"]), str(r["rules_count"]),
        )
    console.print(table)
    console.print(
        "[dim]Mapeamento tag->criterio curado do W3C WCAG 2.1. As tags originais "
        "do axe-core permanecem preservadas em rule_results.tags.[/dim]"
    )


# ---------------------------------------------------------------------------
# export
# ---------------------------------------------------------------------------
@export_app.command("run")
def export_run(
    run_id: int = typer.Argument(...),
    fmt: str = typer.Option("csv", "--format", help="csv|json"),
    out_dir: Path = typer.Option(Path("exports")),
) -> None:
    """Exporta os resultados de uma execucao (nivel avaliacao e nivel regra)."""
    from a11y_piaui.persistence.export import export_run_results

    with session_scope() as session:
        paths = export_run_results(session, run_id, out_dir=out_dir, fmt=fmt)
    for p in paths:
        console.print(f"[green]->[/green] {p}")


@export_app.command("charts")
def export_charts(
    run_id: int = typer.Argument(...),
    out_dir: Path = typer.Option(Path("exports/figures")),
) -> None:
    """Gera as figuras (PNG, 300 DPI) do artigo: severidade, top regras,
    WCAG, presenca digital e dispersao entre municipios."""
    from a11y_piaui.reporting.charts import generate_all

    with session_scope() as session:
        paths = generate_all(session, run_id, out_dir)
    for p in paths:
        console.print(f"[green]->[/green] {p}")


@export_app.command("dashboard")
def export_dashboard_cmd(
    run_id: int = typer.Argument(...),
    out: Path | None = typer.Option(None, help="Padrao: exports/dashboard/run_<id>.html"),
) -> None:
    """Gera o painel HTML acessivel (tabelas, graficos descritos) de uma execucao."""
    from a11y_piaui.reporting.dashboard import export_dashboard

    out = out or Path("exports/dashboard") / f"run_{run_id}.html"
    try:
        with session_scope() as session:
            path = export_dashboard(session, run_id, out)
    except ValueError as exc:
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from exc
    console.print(f"[green]->[/green] {path}")


# ---------------------------------------------------------------------------
def _maybe_override_concurrency(value: int | None) -> None:
    if value is None:
        return
    import os

    os.environ["CRAWLER_CONCURRENCY"] = str(value)
    get_settings.cache_clear()  # type: ignore[attr-defined]
    configure_logging(force=True)


def _print_run_report(report) -> None:  # noqa: ANN001
    console.print(
        f"[bold]execucao #{report.run_id}[/bold] status={report.status.value} "
        f"| total={report.total} sucesso={report.success} "
        f"falhas={report.failed} pulados={report.skipped}"
    )


if __name__ == "__main__":
    app()
