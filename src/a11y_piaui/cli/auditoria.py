"""Nova auditoria em banco próprio, sem tocar nos dados da pesquisa.

Cada auditoria fica em ``auditorias/<nome>/`` (banco e resultados), pasta
ignorada pelo Git; a variável ``A11Y_AUDITORIAS`` muda o local. O catalogo vem
da lista de referência ``dados/municipios.csv`` (os 224 municípios e as URLs da
pesquisa de outubro de 2026).

    a11y-piaui auditoria iniciar 2026-12-01
    a11y-piaui auditoria executar 2026-12-01
    a11y-piaui auditoria repescar 2026-12-01     # em outro dia, só as falhas
    a11y-piaui auditoria relatório 2026-12-01
"""

from __future__ import annotations

import asyncio
import os
import re
from datetime import date
from pathlib import Path

import typer
from rich.console import Console
from sqlalchemy import select

from a11y_piaui.cli import db_ops
from a11y_piaui.config import PROJECT_ROOT, get_settings
from a11y_piaui.db.base import session_scope

auditoria_app = typer.Typer(help=__doc__, no_args_is_help=True)
console = Console()

PASTA_PADRAO = PROJECT_ROOT / "auditorias"
REFERENCIA_PADRAO = PROJECT_ROOT / "dados" / "municipios.csv"
ARQUIVO_BANCO = "a11y_piaui.db"
_NOME_VALIDO = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")


def _pasta(nome: str, base: Path) -> Path:
    if not _NOME_VALIDO.match(nome):
        raise typer.BadParameter("use letras, numeros, '.', '-' ou '_' (ex.: 2026-12-01)")
    return base / nome


def _abrir(nome: str, base: Path) -> Path:
    pasta = _pasta(nome, base)
    banco = pasta / ARQUIVO_BANCO
    if not banco.is_file():
        console.print(
            f"[red]auditoria '{nome}' nao encontrada ({banco}).[/red] "
            f"Crie com: a11y-piaui auditoria iniciar {nome}"
        )
        raise typer.Exit(code=1)
    db_ops.usar_banco(banco)
    return pasta


def _ultima_execucao_principal() -> int | None:
    from a11y_piaui.db.models import EvaluationRun

    with session_scope() as session:
        return session.scalar(
            select(EvaluationRun.id)
            .where(EvaluationRun.parent_run_id.is_(None))
            .order_by(EvaluationRun.id.desc())
        )


def _execucao(informada: int | None) -> int:
    run_id = informada or _ultima_execucao_principal()
    if run_id is None:
        console.print("[red]nenhuma execucao nesta auditoria.[/red]")
        raise typer.Exit(code=1)
    return run_id


def _conferir_axe() -> None:
    from a11y_piaui.accessibility.axe_runner import AxeSource, AxeSourceError

    try:
        AxeSource().load()
    except AxeSourceError as exc:
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from exc


@auditoria_app.command("iniciar")
def iniciar(
    nome: str = typer.Argument(None, help="Nome da auditoria (padrao: data de hoje)."),
    referencia: Path = typer.Option(
        REFERENCIA_PADRAO, exists=True, dir_okay=False, help="CSV de municipios e URLs."
    ),
) -> None:
    """Cria o banco da auditoria e carrega municípios e URLs de referência."""
    from a11y_piaui.discovery.referencia import importar_referencia

    nome = nome or date.today().isoformat()
    pasta = _pasta(nome, _base())
    banco = pasta / ARQUIVO_BANCO
    if banco.exists():
        console.print(f"[red]ja existe {banco}; escolha outro nome.[/red]")
        raise typer.Exit(code=1)
    pasta.mkdir(parents=True, exist_ok=True)
    db_ops.usar_banco(banco)
    db_ops.upgrade()
    db_ops.seed_reference_data()
    with session_scope() as session:
        municipios, urls = importar_referencia(session, referencia)
    console.print(f"[green]auditoria '{nome}' criada:[/green] {banco}")
    console.print(f"{municipios} municipios e {urls} URLs carregados de {referencia.name}.")
    console.print(f"Proximo passo: a11y-piaui auditoria executar {nome}")


@auditoria_app.command("executar")
def executar(
    nome: str = typer.Argument(..., help="Nome dado em 'auditoria iniciar'."),
    limite: int | None = typer.Option(None, help="Avalia so os N primeiros municipios."),
    municipio: list[str] = typer.Option(
        None, "--municipio", "-m", help="Slug de um municipio (repetivel)."
    ),
    concorrencia: int | None = typer.Option(None, help="Sobrescreve CRAWLER_CONCURRENCY."),
) -> None:
    """Avalia os portais (acessa a rede). Cria uma nova execução no banco da auditoria."""
    from a11y_piaui.evaluation.service import EvaluationService

    _abrir(nome, _base())
    if concorrencia is not None:
        os.environ["CRAWLER_CONCURRENCY"] = str(concorrencia)
        get_settings.cache_clear()
    _conferir_axe()
    report = asyncio.run(
        EvaluationService().run_full(
            only_slugs=list(municipio or []) or None, limit=limite, label=f"auditoria-{nome}"
        )
    )
    console.print(
        f"[bold]execucao #{report.run_id}[/bold] {report.status.value}: "
        f"{report.success} avaliados, {report.failed} falhas, {report.skipped} sem URL"
    )
    console.print(f"Relatorio: a11y-piaui auditoria relatorio {nome}")


@auditoria_app.command("repescar")
def repescar(
    nome: str = typer.Argument(...),
    execucao: int | None = typer.Option(None, help="Padrao: ultima execucao principal."),
) -> None:
    """Reavalia só os municípios que falharam (rode em outro dia)."""
    from a11y_piaui.evaluation.service import EvaluationService

    _abrir(nome, _base())
    run_id = _execucao(execucao)
    _conferir_axe()
    report = asyncio.run(EvaluationService().retry_failed(run_id, label=f"repescagem-{nome}"))
    console.print(
        f"[bold]execucao #{report.run_id}[/bold] (repescagem da #{run_id}): "
        f"{report.success} avaliados, {report.failed} falhas"
    )


@auditoria_app.command("relatorio")
def relatorio(
    nome: str = typer.Argument(...),
    execucao: int | None = typer.Option(None, help="Padrao: ultima execucao principal."),
) -> None:
    """Gera CSVs, figuras e o painel HTML da execução (repescagens incluidas)."""
    from a11y_piaui.metrics.queries import run_summary
    from a11y_piaui.persistence.export import export_run_results
    from a11y_piaui.reporting.charts import generate_all
    from a11y_piaui.reporting.dashboard import export_dashboard

    pasta = _abrir(nome, _base())
    run_id = _execucao(execucao)
    destino = pasta / "resultados" / f"execucao_{run_id}"
    with session_scope() as session:
        csvs = export_run_results(session, run_id, out_dir=destino, fmt="csv", consolidado=True)
        figuras = generate_all(session, run_id, destino / "figuras")
        painel = export_dashboard(session, run_id, destino / "painel.html")
        resumo = run_summary(session, run_id)
    console.print(
        f"execucao #{run_id}: {resumo.successful} portais avaliados, "
        f"{resumo.sites_with_violations} com violacao, {resumo.total_violations} violacoes, "
        f"{resumo.total_violation_nodes} nos afetados"
    )
    for caminho in [*csvs, *figuras, painel]:
        console.print(f"[green]->[/green] {caminho}")


def _base() -> Path:
    return Path(os.environ.get("A11Y_AUDITORIAS", PASTA_PADRAO))
