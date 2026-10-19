"""Painel HTML acessivel com os resultados de uma execucao.

Gera um unico arquivo HTML autocontido (CSS e JS embutidos) a partir das
mesmas consultas usadas pela CLI e pelas figuras (``metrics.queries`` /
``metrics.presence``); nenhuma agregacao e duplicada aqui.

Decisoes de acessibilidade:

* todo o conteudo e HTML estatico: tabelas e textos funcionam sem JavaScript;
  o JS so acrescenta ordenacao e filtro (melhoria progressiva);
* cada grafico e um ``role="img"`` com resumo curto em ``aria-label``, uma
  descricao textual visivel (gerada a partir dos dados) e a tabela completa
  logo abaixo -- o grafico nunca e a unica fonte da informacao;
* tabelas com ``<caption>``, ``<th scope>`` e ``aria-sort`` quando ordenadas;
* severidade comunicada por texto, nunca so por cor.
"""

from __future__ import annotations

import json
import statistics
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from html import escape
from importlib.resources import files
from pathlib import Path

from sqlalchemy.orm import Session

from a11y_piaui.db.models import EvaluationRun
from a11y_piaui.enums import PresenceCategory
from a11y_piaui.logging_conf import get_logger
from a11y_piaui.metrics.presence import PresenceReport, presence_report
from a11y_piaui.metrics.queries import (
    RunSummary,
    run_summary,
    site_results,
    top_rules,
    violations_by_impact,
    violations_per_site,
    wcag_breakdown,
)

logger = get_logger(__name__)

_ASSETS = files("a11y_piaui.reporting") / "dashboard_assets"

PRESENCE_LABELS: dict[str, str] = {
    PresenceCategory.AVALIADO.value: "Portal avaliado",
    PresenceCategory.SEM_SITE.value: "Sem portal identificado",
    PresenceCategory.INDISPONIVEL.value: "Indisponível em 2 tentativas",
    PresenceCategory.BLOQUEIO.value: "Bloqueio ao acesso automatizado",
    PresenceCategory.AGUARDA_2A_TENTATIVA.value: "Pendente: aguarda 2ª tentativa",
    PresenceCategory.URL_PENDENTE_REVISAO.value: "Pendente: URL em revisão",
    PresenceCategory.ERRO_FERRAMENTA.value: "Pendente: erro da ferramenta",
    PresenceCategory.NAO_AVALIADO.value: "Pendente: não avaliado",
}
IMPACT_LABELS: dict[str, str] = {
    "critical": "Crítico", "serious": "Sério", "moderate": "Moderado", "minor": "Menor",
    "unknown": "Sem classificação",
}
_IMPACT_ORDER = ["critical", "serious", "moderate", "minor"]


# ---------------------------------------------------------------------------
# Dados
# ---------------------------------------------------------------------------
@dataclass(slots=True)
class DashboardData:
    run: EvaluationRun
    summary: RunSummary
    presence: PresenceReport
    impact: dict[str, int]
    rules: list[dict]
    wcag: list[dict]
    per_site: list[int]
    sites: dict[str, dict[str, int]]
    generated_at: datetime = field(default_factory=lambda: datetime.now(UTC))


def collect(session: Session, run_id: int) -> DashboardData:
    """Reune os dados do painel. Falha cedo se a execucao nao existir."""
    run = session.get(EvaluationRun, run_id)
    if run is None:
        raise ValueError(f"execucao {run_id} nao encontrada")
    return DashboardData(
        run=run,
        summary=run_summary(session, run_id),
        presence=presence_report(session, run_id),
        impact=violations_by_impact(session, run_id),
        rules=top_rules(session, run_id, limit=None),
        wcag=wcag_breakdown(session, run_id),
        per_site=violations_per_site(session, run_id),
        sites=site_results(session, run_id),
    )


# ---------------------------------------------------------------------------
# Formatacao (pt-BR)
# ---------------------------------------------------------------------------
def fmt_int(value: int | float) -> str:
    return f"{int(value):,}".replace(",", ".")


def fmt_dec(value: float, digits: int = 1) -> str:
    return f"{value:,.{digits}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def fmt_pct(part: float, total: float) -> str:
    return f"{fmt_dec(100 * part / total)}%" if total else "0,0%"


def fmt_dt(value: datetime | None) -> str:
    return value.strftime("%d/%m/%Y %H:%M UTC") if value else "não registrado"


def plural(n: int, singular: str, plural_form: str) -> str:
    return f"{fmt_int(n)} {singular if n == 1 else plural_form}"


def join_pt(items: Sequence[str], conj: str = "e") -> str:
    """'a', 'a e b', 'a, b e c'."""
    if len(items) <= 1:
        return "".join(items)
    return f"{', '.join(items[:-1])} {conj} {items[-1]}"


def nice_axis(max_value: float, ticks: int = 4) -> tuple[float, float]:
    """(limite do eixo, passo) com passos 1/2/2,5/5 x 10^n cobrindo ``max_value``."""
    if max_value <= 0:
        return 1.0, 1.0
    raw = max_value / ticks
    magnitude = 10 ** (len(str(int(raw))) - 1) if raw >= 1 else 1
    step = next(m * magnitude for m in (1, 2, 2.5, 5, 10) if m * magnitude >= raw)
    top = step * -(-max_value // step)
    return float(top), float(step)


# ---------------------------------------------------------------------------
# Descricoes textuais dos graficos (geradas a partir dos dados)
# ---------------------------------------------------------------------------
def describe_presence(counts: dict[str, int]) -> str:
    total = sum(counts.values())
    parts = [
        f"{fmt_int(n)} ({fmt_pct(n, total)}) em “{PRESENCE_LABELS[k].lower()}”"
        for k, n in sorted(counts.items(), key=lambda kv: -kv[1])
        if n
    ]
    return f"Dos {fmt_int(total)} municípios do catálogo, {join_pt(parts)}."


def describe_impact(impact: dict[str, int]) -> str:
    total = sum(impact.values())
    if not total:
        return "Nenhum elemento com violação foi registrado."
    present = [k for k in _IMPACT_ORDER if impact.get(k)]
    absent = [IMPACT_LABELS[k].lower() for k in _IMPACT_ORDER if not impact.get(k)]
    text = (
        f"Dos {fmt_int(total)} elementos com violação, "
        + join_pt([
            f"{fmt_int(impact[k])} ({fmt_pct(impact[k], total)}) têm impacto "
            f"{IMPACT_LABELS[k].lower()}" for k in present
        ])
        + "."
    )
    if absent:
        text += f" Não houve elementos com impacto {join_pt(absent, 'ou')}."
    return text


def describe_rules(rules: list[dict], evaluated: int, top: int = 3) -> str:
    if not rules:
        return "Nenhuma regra foi violada nos portais avaliados."
    items = [
        f"{r['rule_id']} ({fmt_int(r['sites_affected'])} portais, "
        f"{fmt_dec(r['pct_sites'])}%)" for r in rules[:top]
    ]
    return (
        f"Entre os {fmt_int(evaluated)} portais avaliados, as regras mais recorrentes são "
        f"{join_pt(items)}. Ao todo, {fmt_int(len(rules))} regras distintas foram violadas."
    )


def describe_wcag(wcag: list[dict], top: int = 3) -> str:
    if not wcag:
        return "Nenhuma violação foi associada a critérios do WCAG 2.1."
    items = [
        f"{c['success_criterion']} {c['title']} ({fmt_int(c['nodes'])} elementos)"
        for c in wcag[:top]
    ]
    return (
        f"Os critérios de sucesso com mais elementos afetados são {join_pt(items)}. "
        f"{fmt_int(len(wcag))} critérios tiveram ao menos uma violação."
    )


def describe_distribution(values: list[int]) -> str:
    if not values:
        return "Nenhum portal foi avaliado com sucesso."
    zero = values.count(0)
    return (
        f"Nos {fmt_int(len(values))} portais avaliados, o número de regras violadas por "
        f"portal varia de {min(values)} a {max(values)}, com média de "
        f"{fmt_dec(statistics.mean(values))} e mediana de "
        f"{fmt_dec(statistics.median(values))}. {plural(zero, 'portal', 'portais')} "
        f"({fmt_pct(zero, len(values))}) não {'teve' if zero == 1 else 'tiveram'} "
        "violação detectada."
    )


# ---------------------------------------------------------------------------
# Componentes HTML
# ---------------------------------------------------------------------------
@dataclass(slots=True)
class Col:
    label: str
    numeric: bool = False


def table(
    table_id: str, caption: str, cols: Sequence[Col], rows: Sequence[Sequence[str]],
    *, sortable: bool = False, sort_values: Sequence[Sequence[str]] | None = None,
) -> str:
    """Tabela de dados. ``rows`` ja vem em HTML seguro; a 1a coluna e cabecalho da linha."""
    head = "".join(
        f'<th scope="col"{" class=\"num\"" if c.numeric else ""}>{escape(c.label)}</th>'
        for c in cols
    )
    body = []
    for r_idx, row in enumerate(rows):
        cells = []
        for c_idx, (col, cell) in enumerate(zip(cols, row, strict=True)):
            tag = "th scope=\"row\"" if c_idx == 0 else "td"
            classes = ' class="num"' if col.numeric else ""
            data = (
                f' data-sort="{escape(sort_values[r_idx][c_idx])}"' if sort_values else ""
            )
            cells.append(f"<{tag}{classes}{data}>{cell}</{tag.split()[0]}>")
        body.append(f"<tr>{''.join(cells)}</tr>")
    attrs = ' data-sortable="true"' if sortable else ""
    return (
        f'<div class="table-wrap" role="region" aria-labelledby="{table_id}-cap" tabindex="0">'
        f'<table id="{table_id}"{attrs}><caption id="{table_id}-cap">{escape(caption)}</caption>'
        f"<thead><tr>{head}</tr></thead><tbody>{''.join(body)}</tbody></table></div>"
    )


@dataclass(slots=True)
class Bar:
    label: str
    value: float
    value_text: str
    tone: str = "accent"


def bar_chart(title: str, summary: str, description: str, bars: Sequence[Bar],
              *, axis_label: str) -> str:
    """Barras horizontais em escala, com eixo e descricao textual visivel."""
    top, step = nice_axis(max((b.value for b in bars), default=0))
    ticks = [step * i for i in range(int(round(top / step)) + 1)]
    tick_html = "".join(
        f'<span class="tick" style="--pos:{100 * t / top:.3f}%">{fmt_int(t)}</span>'
        for t in ticks
    )
    rows = "".join(
        f'<div class="bar-row"><span class="bar-label">{escape(b.label)}</span>'
        f'<span class="bar-track" style="--w:{100 * b.value / top:.3f}%">'
        f'<span class="bar tone-{b.tone}"></span>'
        f'<span class="bar-value">{escape(b.value_text)}</span></span></div>'
        for b in bars
    )
    return (
        '<figure class="chart">'
        f'<figcaption><span class="chart-title">{escape(title)}</span>'
        f'<span class="chart-desc">{escape(description)}</span></figcaption>'
        f'<div class="bars" role="img" aria-label="{escape(summary)}" '
        f'style="--grid:{100 * step / top:.3f}%">{rows}'
        f'<div class="bar-row axis" aria-hidden="true"><span class="bar-label"></span>'
        f'<span class="bar-track">{tick_html}</span></div>'
        f'<p class="axis-label" aria-hidden="true">{escape(axis_label)}</p></div>'
        "</figure>"
    )


def histogram(title: str, summary: str, description: str, values: list[int]) -> str:
    """Uma coluna por valor inteiro (0..max) -- escala exata, sem agrupamento."""
    counts = Counter(values)
    max_x = max(values, default=0)
    top, _ = nice_axis(max(counts.values(), default=0))
    cols = "".join(
        f'<div class="hcol"><div class="hplot"><span class="hcount">{counts.get(x, 0)}</span>'
        f'<span class="hbar" style="--h:{100 * counts.get(x, 0) / top:.3f}%"></span></div>'
        f'<span class="hx">{x}</span></div>'
        for x in range(max_x + 1)
    )
    return (
        '<figure class="chart">'
        f'<figcaption><span class="chart-title">{escape(title)}</span>'
        f'<span class="chart-desc">{escape(description)}</span></figcaption>'
        '<div class="histogram" tabindex="0" role="region" aria-label="Área do histograma">'
        f'<div role="img" aria-label="{escape(summary)}">'
        f'<div class="hcols" style="--n:{max_x + 1}">{cols}</div>'
        '<p class="axis-label" aria-hidden="true">Regras violadas por portal '
        "(eixo horizontal) × número de portais (altura)</p></div></div></figure>"
    )


def section(section_id: str, title: str, *content: str) -> str:
    return (
        f'<section id="{section_id}" aria-labelledby="{section_id}-h">'
        f'<h2 id="{section_id}-h">{escape(title)}</h2>{"".join(content)}</section>'
    )


# ---------------------------------------------------------------------------
# Secoes
# ---------------------------------------------------------------------------
def _kpis(d: DashboardData) -> str:
    s = d.summary
    items = [
        ("Municípios no catálogo", fmt_int(len(d.presence.rows))),
        ("Portais avaliados", fmt_int(s.successful)),
        ("Portais com ao menos 1 violação", f"{fmt_int(s.sites_with_violations)} "
         f"({fmt_pct(s.sites_with_violations, s.successful)})"),
        ("Ocorrências de regras violadas", fmt_int(s.total_violations)),
        ("Elementos afetados", fmt_int(s.total_violation_nodes)),
        ("Pontos de atenção (verificação manual)", fmt_int(s.total_incomplete)),
    ]
    dl = "".join(
        f'<div class="kpi"><dt>{escape(k)}</dt><dd>{escape(v)}</dd></div>' for k, v in items
    )
    return f'<dl class="kpis">{dl}</dl>'


def _presence_section(d: DashboardData) -> str:
    counts = {k: v for k, v in d.presence.counts.items() if v}
    total = sum(counts.values())
    bars = [
        Bar(PRESENCE_LABELS[k], v, f"{fmt_int(v)} ({fmt_pct(v, total)})",
            "accent" if k == PresenceCategory.AVALIADO.value else "muted")
        for k, v in sorted(counts.items(), key=lambda kv: -kv[1])
    ]
    desc = describe_presence(counts)
    rows = [[escape(b.label), fmt_int(b.value), fmt_pct(b.value, total)] for b in bars]
    return section(
        "cobertura", "Cobertura da coleta",
        bar_chart("Situação dos municípios na coleta", f"Gráfico de barras. {desc}", desc, bars,
                  axis_label="Número de municípios"),
        table("t-cobertura", "Municípios por situação na coleta",
              [Col("Situação"), Col("Municípios", True), Col("% do total", True)], rows),
    )


def _impact_section(d: DashboardData) -> str:
    total = sum(d.impact.values())
    keys = [k for k in _IMPACT_ORDER if k in d.impact]
    bars = [
        Bar(IMPACT_LABELS[k], d.impact[k], f"{fmt_int(d.impact[k])} "
            f"({fmt_pct(d.impact[k], total)})", f"impact-{k}")
        for k in keys
    ]
    desc = describe_impact(d.impact)
    rows = [[escape(IMPACT_LABELS[k]), fmt_int(d.impact[k]), fmt_pct(d.impact[k], total)]
            for k in keys]
    return section(
        "severidade", "Severidade das violações",
        bar_chart("Elementos afetados por nível de impacto (axe-core)",
                  f"Gráfico de barras. {desc}", desc, bars, axis_label="Elementos afetados"),
        table("t-severidade", "Elementos afetados por nível de impacto",
              [Col("Impacto"), Col("Elementos", True), Col("% dos elementos", True)], rows),
    )


def _rules_section(d: DashboardData, chart_limit: int = 10) -> str:
    evaluated = d.summary.successful
    desc = describe_rules(d.rules, evaluated)
    bars = [Bar(r["rule_id"], r["pct_sites"], f"{fmt_dec(r['pct_sites'])}%")
            for r in d.rules[:chart_limit]]
    rows, sort_values = [], []
    for r in d.rules:
        impact = r["impact"].value if hasattr(r["impact"], "value") else (r["impact"] or "unknown")
        doc = (
            f'<a href="{escape(r["help_url"])}" target="_blank" rel="noopener">'
            f'Documentação<span class="sr-only"> da regra {escape(r["rule_id"])} '
            "(abre em nova aba)</span></a>" if r.get("help_url") else "—"
        )
        rows.append([
            f'<code lang="en">{escape(r["rule_id"])}</code>',
            f'<span lang="en">{escape(r.get("help") or r.get("description") or "")}</span>',
            f'<span class="sev sev-{impact}">{IMPACT_LABELS.get(impact, impact)}</span>',
            fmt_int(r["sites_affected"]), f"{fmt_dec(r['pct_sites'])}%",
            fmt_int(r["total_nodes"]), doc,
        ])
        sort_values.append([
            r["rule_id"], r.get("help") or "", str(_IMPACT_ORDER[::-1].index(impact) + 1
                                                   if impact in _IMPACT_ORDER else 0),
            str(r["sites_affected"]), str(r["pct_sites"]), str(r["total_nodes"]), "",
        ])
    return section(
        "regras", "Barreiras mais recorrentes",
        bar_chart(f"As {len(bars)} regras do axe-core violadas em mais portais",
                  f"Gráfico de barras. {desc}", desc, bars,
                  axis_label="% dos portais avaliados com a violação"),
        '<p class="note">A descrição de cada regra é o texto original do axe-core, '
        "em inglês.</p>",
        table("t-regras", f"Todas as regras violadas ({len(d.rules)})",
              [Col("Regra"), Col("Descrição (axe-core)"), Col("Impacto"),
               Col("Portais", True), Col("% portais", True), Col("Elementos", True),
               Col("Referência")], rows, sortable=True, sort_values=sort_values),
    )


def _wcag_section(d: DashboardData) -> str:
    desc = describe_wcag(d.wcag)
    rows = [
        [escape(c["success_criterion"]), escape(c["title"]), escape(c["level"]),
         fmt_int(c["nodes"]), ", ".join(f'<code lang="en">{escape(r)}</code>'
                                       for r in c["rules"])]
        for c in d.wcag
    ]
    sort_values = [
        [c["success_criterion"], c["title"], c["level"], str(c["nodes"]), ""] for c in d.wcag
    ]
    return section(
        "wcag", "Critérios de sucesso do WCAG 2.1",
        f'<p class="lede">{escape(desc)}</p>',
        table("t-wcag", "Elementos afetados por critério de sucesso",
              [Col("Critério"), Col("Título"), Col("Nível"), Col("Elementos", True),
               Col("Regras do axe-core")], rows, sortable=True, sort_values=sort_values),
    )


def _distribution_section(d: DashboardData) -> str:
    desc = describe_distribution(d.per_site)
    counts = Counter(d.per_site)
    rows = [[str(x), fmt_int(counts.get(x, 0)), fmt_pct(counts.get(x, 0), len(d.per_site))]
            for x in range(max(d.per_site, default=0) + 1)]
    return section(
        "distribuicao", "Distribuição entre os portais",
        histogram("Quantos portais violam quantas regras", f"Histograma. {desc}", desc,
                  d.per_site),
        table("t-distribuicao", "Portais por número de regras violadas",
              [Col("Regras violadas"), Col("Portais", True), Col("% dos avaliados", True)],
              rows),
    )


def _municipalities_section(d: DashboardData) -> str:
    rows, sort_values = [], []
    for r in d.presence.rows:
        site = d.sites.get(r["slug"])
        url = r["url"]
        link = (
            f'<a href="{escape(url)}" target="_blank" rel="noopener">{escape(url)}'
            '<span class="sr-only"> (abre em nova aba)</span></a>' if url else "—"
        )
        nums = [site["violations"], site["violation_nodes"], site["incomplete"]] if site else []
        rows.append([
            escape(r["municipio"]), escape(PRESENCE_LABELS[r["categoria"]]),
            *(fmt_int(n) for n in nums), *(["—"] * (3 - len(nums))), link,
        ])
        sort_values.append([
            r["municipio"], PRESENCE_LABELS[r["categoria"]],
            *(str(n) for n in nums), *(["-1"] * (3 - len(nums))), url,
        ])
    options = "".join(
        f'<option value="{escape(PRESENCE_LABELS[k])}">{escape(PRESENCE_LABELS[k])}</option>'
        for k, v in d.presence.counts.items() if v
    )
    controls = (
        '<form class="filters" role="search" aria-label="Filtrar municípios" '
        'data-filter-for="t-municipios" hidden>'
        '<div class="field"><label for="f-nome">Nome do município</label>'
        '<input id="f-nome" type="search" autocomplete="off"></div>'
        '<div class="field"><label for="f-situacao">Situação</label>'
        f'<select id="f-situacao"><option value="">Todas</option>{options}</select></div>'
        '<p id="f-status" class="filter-status" role="status" aria-live="polite"></p></form>'
    )
    return section(
        "municipios", "Resultados por município",
        '<p class="note">“—” indica que o portal não foi avaliado nesta execução. '
        "Ordene clicando no cabeçalho das colunas.</p>",
        controls,
        table("t-municipios", f"Todos os municípios ({len(rows)})",
              [Col("Município"), Col("Situação"), Col("Regras violadas", True),
               Col("Elementos afetados", True), Col("Pontos de atenção", True), Col("Portal")],
              rows, sortable=True, sort_values=sort_values),
    )


def _run_meta(d: DashboardData) -> str:
    run, cfg, ver = d.run, d.run.config_snapshot or {}, d.run.tool_versions or {}
    playwright = ver.get("playwright", "não registrada")
    if playwright in {"unknown", "unavailable"}:
        playwright = "não registrada nesta execução"
    items = [
        ("Execução", f"nº {run.id}" + (f" ({run.label})" if run.label else "")),
        ("Período", f"{fmt_dt(run.started_at)} a {fmt_dt(run.finished_at)}"),
        ("Escopo", "Página inicial de cada portal"
         if cfg.get("scope") == "homepage" else str(cfg.get("scope", "não registrado"))),
        ("Regras aplicadas", ", ".join(cfg.get("axe_run_tags", [])) or "todas (sem filtro)"),
        ("Ferramentas", f"axe-core {ver.get('axe_core', '?')}, Playwright {playwright}, "
                        f"navegador {cfg.get('browser', '?')}, Python {ver.get('python', '?')}"),
        ("Viewport", str(cfg.get("viewport", "não registrado"))),
    ]
    rows = "".join(
        f"<div><dt>{escape(k)}</dt><dd>{escape(v)}</dd></div>" for k, v in items
    )
    return f'<dl class="meta">{rows}</dl>'


def _pending_notice(d: DashboardData) -> str:
    if not d.presence.pending:
        return ""
    return (
        '<aside class="notice" aria-labelledby="pend-h"><h2 id="pend-h">Resultados '
        "preliminares</h2><p>"
        f"{plural(d.presence.pending, 'município', 'municípios')} "
        f"{'ainda está' if d.presence.pending == 1 else 'ainda estão'} em situação pendente "
        "(falharam uma vez e precisam de nova tentativa em outro dia, conforme a "
        "metodologia). Os números deste painel ainda não são finais.</p></aside>"
    )


_NAV = [
    ("cobertura", "Cobertura"), ("severidade", "Severidade"), ("regras", "Regras"),
    ("wcag", "WCAG 2.1"), ("distribuicao", "Distribuição"), ("municipios", "Municípios"),
]


def render(d: DashboardData) -> str:
    css = (_ASSETS / "dashboard.css").read_text(encoding="utf-8")
    js = (_ASSETS / "dashboard.js").read_text(encoding="utf-8")
    nav = "".join(f'<li><a href="#{i}">{escape(t)}</a></li>' for i, t in _NAV)
    title = "Acessibilidade dos portais municipais do Piauí"
    provenance = json.dumps(
        {"run_id": d.run.id, "generated_at": d.generated_at.isoformat()}, ensure_ascii=False
    )
    return f"""<!doctype html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>Painel WCAG Piauí</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Atkinson+Hyperlegible+Mono:wght@400;600&family=Atkinson+Hyperlegible+Next:wght@400;600;700&display=swap">
<style>{css}</style>
</head>
<body>
<div class="page" lang="pt-BR">
<a class="skip" href="#conteudo">Pular para o conteúdo</a>
<header class="masthead">
<p class="eyebrow">Diagnóstico automatizado · WCAG 2.1 níveis A e AA</p>
<h1>{escape(title)}</h1>
{_run_meta(d)}
<p class="caveat"><strong>Como ler:</strong> os resultados vêm de avaliação automatizada
(axe-core) e indicam <em>não conformidades detectáveis</em>; não equivalem a uma
certificação de conformidade. “Pontos de atenção” são itens que a ferramenta não
conseguiu decidir sozinha e exigem verificação manual — não são violações confirmadas.</p>
</header>
<nav aria-label="Seções do painel"><ul>{nav}</ul></nav>
<p id="anuncio" class="sr-only" role="status" aria-live="polite"></p>
<main id="conteudo" tabindex="-1">
{_pending_notice(d)}
<section id="resumo" aria-labelledby="resumo-h"><h2 id="resumo-h">Resumo</h2>{_kpis(d)}</section>
{_presence_section(d)}
{_impact_section(d)}
{_rules_section(d)}
{_wcag_section(d)}
{_distribution_section(d)}
{_municipalities_section(d)}
</main>
<footer><p>Gerado em {escape(fmt_dt(d.generated_at))} pelo comando
<code>a11y-piaui export dashboard {d.run.id}</code> a partir do banco do projeto.
Todos os números vêm das mesmas consultas usadas na CLI e nas figuras do artigo.</p></footer>
</div>
<script type="application/json" id="provenance">{provenance}</script>
<script>{js}</script>
</body>
</html>
"""


def export_dashboard(session: Session, run_id: int, out_path: Path) -> Path:
    """Gera o painel de ``run_id`` em ``out_path`` (HTML autocontido)."""
    out_path = Path(out_path)
    html = render(collect(session, run_id))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(html, encoding="utf-8")
    logger.info("painel da execucao %s gerado: %s", run_id, out_path)
    return out_path
