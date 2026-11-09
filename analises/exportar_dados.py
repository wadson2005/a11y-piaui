"""Gera o conjunto de dados derivado em ``dados/`` a partir do banco congelado.

Entradas (privadas, fora do repositorio): o banco congelado da pesquisa e o log
da coleta de referencia. Saidas (versionadas): CSVs sem HTML capturado, sem
seletores de elementos e sem nomes de fornecedores, e-mails, telefones ou
enderecos IP. Ver ``dados/LEIAME.md``.

    python analises/exportar_dados.py --banco <congelado.db> --log <a11y_piaui.log>
"""

from __future__ import annotations

import argparse
import csv
import json
import os
from pathlib import Path

from comum import (
    EXECUCAO_REFERENCIA,
    abrir_banco,
    avaliacoes_analisadas,
    sha256,
)
from creditos import fornecedores
from enderecos_ip import contar_por_ip
from sqlalchemy import select

from a11y_piaui.db.models import (
    EvaluationRun,
    Municipality,
    MunicipalitySite,
    RuleResult,
    SiteEvaluation,
    WcagCriterion,
)
from a11y_piaui.enums import ResultGroup
from a11y_piaui.metrics.presence import presence_report

DADOS = Path(__file__).resolve().parents[1] / "dados"
GRUPOS_EXPORTADOS = (ResultGroup.VIOLATIONS, ResultGroup.INCOMPLETE)


def _data(valor) -> str:  # noqa: ANN001
    return valor.isoformat(sep=" ") if valor is not None else ""


def _valor(enum_ou_texto) -> str:  # noqa: ANN001
    if enum_ou_texto is None:
        return ""
    return getattr(enum_ou_texto, "value", enum_ou_texto)


def _gravar(nome: str, colunas: list[str], linhas: list[list]) -> Path:
    caminho = DADOS / nome
    with caminho.open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(colunas)
        w.writerows(linhas)
    print(f"{caminho.relative_to(DADOS.parent)}: {len(linhas)} linhas")
    return caminho


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--banco", default=os.environ.get("A11Y_BANCO_CONGELADO"))
    parser.add_argument("--log", required=True, help="logs/a11y_piaui.log da coleta")
    args = parser.parse_args()
    if not args.banco:
        parser.error("informe --banco")
    DADOS.mkdir(exist_ok=True)
    session = abrir_banco(args.banco)

    # Municipios, URL de referencia e situacao na coleta de referencia
    presenca = {r["ibge_code"]: r for r in presence_report(session, EXECUCAO_REFERENCIA).rows}
    linhas = []
    for mun, site in session.execute(
        select(Municipality, MunicipalitySite)
        .join(MunicipalitySite, MunicipalitySite.municipality_id == Municipality.id)
        .order_by(Municipality.ibge_code)
    ):
        fonte = site.confirmation_source or ""
        linhas.append(
            [
                mun.ibge_code,
                mun.name,
                mun.slug,
                mun.microregion or "",
                mun.mesoregion or "",
                site.url or "",
                "lote" if fonte.startswith("confirmacao em lote") else "individual",
                fonte,
                presenca[mun.ibge_code]["categoria"],
            ]
        )
    _gravar(
        "municipios.csv",
        [
            "ibge_code",
            "municipio",
            "slug",
            "microrregiao",
            "mesorregiao",
            "url_referencia",
            "confirmacao",
            "fonte_confirmacao",
            "situacao_coleta_referencia",
        ],
        linhas,
    )

    # Execucoes
    runs = list(session.scalars(select(EvaluationRun).order_by(EvaluationRun.id)))
    _gravar(
        "execucoes.csv",
        [
            "execucao",
            "rotulo",
            "tipo",
            "execucao_origem",
            "status",
            "inicio_utc",
            "fim_utc",
            "alvos",
            "concluidas",
            "falhas",
            "configuracao",
            "versoes",
            "notas",
        ],
        [
            [
                r.id,
                r.label or "",
                _valor(r.trigger),
                r.parent_run_id or "",
                _valor(r.status),
                _data(r.started_at),
                _data(r.finished_at),
                r.total_targets,
                r.completed_count,
                r.failed_count,
                json.dumps(r.config_snapshot, ensure_ascii=False, sort_keys=True),
                json.dumps(r.tool_versions, ensure_ascii=False, sort_keys=True),
                r.notes or "",
            ]
            for r in runs
        ],
    )

    # Avaliacoes: todas as execucoes; marca as que entram nas metricas de cada
    # execucao principal (avaliacao final por municipio, sem falhas nem exclusoes)
    nas_metricas: dict[int, int] = {}
    for r in runs:
        if r.parent_run_id is None:
            for ev_id in avaliacoes_analisadas(session, r.id):
                nas_metricas[ev_id] = r.id
    ibge = dict(session.execute(select(Municipality.id, Municipality.ibge_code)).all())
    avaliacoes = list(session.scalars(select(SiteEvaluation).order_by(SiteEvaluation.id)))
    _gravar(
        "avaliacoes.csv",
        [
            "avaliacao",
            "execucao",
            "ibge_code",
            "url_solicitada",
            "url_final",
            "status",
            "http_status",
            "tipo_erro",
            "mensagem_erro",
            "inicio_utc",
            "fim_utc",
            "duracao_ms",
            "tentativas",
            "titulo_pagina",
            "versao_axe",
            "janela",
            "certificado_invalido",
            "confirmacao_url",
            "regras_violadas",
            "nos_violacao",
            "incomplete",
            "aprovadas",
            "nao_aplicaveis",
            "exclusao_manual",
            "exclusao_manual_em",
            "nas_metricas_da_execucao",
        ],
        [
            [
                e.id,
                e.run_id,
                ibge[e.municipality_id],
                e.requested_url or "",
                e.final_url or "",
                _valor(e.status),
                e.http_status or "",
                e.error_type or "",
                (e.error_message or "").splitlines()[0][:300] if e.error_message else "",
                _data(e.started_at),
                _data(e.finished_at),
                e.duration_ms or "",
                e.attempts,
                e.page_title or "",
                e.axe_version or "",
                e.viewport or "",
                int(e.ssl_invalid),
                _valor(e.site_confirmation_status),
                _num(e.violations_count),
                _num(e.violation_nodes_count),
                _num(e.incomplete_count),
                _num(e.passes_count),
                _num(e.inapplicable_count),
                e.manual_exclusion_reason or "",
                _data(e.manual_exclusion_at),
                nas_metricas.get(e.id, ""),
            ]
            for e in avaliacoes
        ],
    )

    # Regras (violacoes e incomplete), sem nos nem HTML
    regras = session.scalars(
        select(RuleResult)
        .where(RuleResult.result_group.in_(GRUPOS_EXPORTADOS))
        .order_by(RuleResult.site_evaluation_id, RuleResult.result_group, RuleResult.rule_id)
    )
    _gravar(
        "regras.csv",
        ["avaliacao", "grupo", "regra", "impacto", "nos", "tags"],
        [
            [
                r.site_evaluation_id,
                _valor(r.result_group),
                r.rule_id,
                r.impact or "",
                r.nodes_count,
                ";".join(r.tags or []),
            ]
            for r in regras
        ],
    )

    _gravar(
        "criterios_wcag.csv",
        [
            "tag_axe",
            "versao_wcag",
            "criterio",
            "nivel",
            "titulo",
            "fonte_url",
            "data_consulta_registrada",
        ],
        [
            [
                c.axe_tag,
                c.wcag_version,
                c.success_criterion,
                c.level,
                c.title,
                c.source_url or "",
                c.retrieved_at or "",
            ]
            for c in session.scalars(select(WcagCriterion).order_by(WcagCriterion.axe_tag))
        ],
    )

    # Creditos de desenvolvedor (rotulos anonimizados) na coleta de referencia
    ids = avaliacoes_analisadas(session, EXECUCAO_REFERENCIA)
    _gravar(
        "creditos_desenvolvedor.csv",
        ["avaliacao", "fornecedor", "tipo"],
        sorted(
            [ev, f"Fornecedor {f.rotulo}", "e-mail" if f.e_email else "empresa"]
            for f in fornecedores(session, ids)
            for ev in f.avaliacoes
        ),
    )

    run, por_ip = contar_por_ip(session, Path(args.log))
    _gravar(
        "enderecos_ip.csv",
        ["execucao", "rotulo_ip", "urls"],
        [[run.id, f"IP-{i}", n] for i, (n, _) in enumerate(por_ip, start=1)],
    )

    (DADOS / "ORIGEM.txt").write_text(
        f"Gerado por analises/exportar_dados.py a partir do banco congelado\n"
        f"SHA-256 do banco: {sha256(args.banco)}\n"
        f"SHA-256 do log: {sha256(args.log)}\n",
        encoding="utf-8",
    )


def _num(valor) -> int | str:  # noqa: ANN001
    return "" if valor is None else valor


if __name__ == "__main__":
    main()
