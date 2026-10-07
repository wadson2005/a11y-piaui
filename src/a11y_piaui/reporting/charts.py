"""Graficos estaticos (PNG, 300 DPI) para o artigo do TCC.

Cada funcao le os dados via ``metrics.queries`` / ``metrics.presence`` (nenhuma
agregacao e duplicada aqui) e salva uma figura pronta para
``\\includegraphics`` no LaTeX. Nao ha dependencia de rede nem de navegador.

Paleta: uma unica tonalidade (azul) para graficos de magnitude simples, e uma
rampa sequencial (vermelho, claro->escuro) para severidade -- ordinal por
natureza, entao a ordem de leitura se mantem mesmo impresso em preto e branco.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # execucao headless (CLI), sem display
import matplotlib.pyplot as plt  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from a11y_piaui.metrics.presence import presence_report  # noqa: E402
from a11y_piaui.metrics.queries import (  # noqa: E402
    top_rules,
    violations_by_impact,
    violations_per_site,
    wcag_breakdown,
)

_DPI = 300
_BLUE = "#2a78d6"  # slot categorico 1 da paleta validada (sequencial default)
_MUTED = "#898781"  # ink muted (eixos/labels)
_GRID = "#e1e0d9"  # gridline hairline
_SEVERITY_ORDER = ["minor", "moderate", "serious", "critical"]
_SEVERITY_LABELS = {
    "minor": "Minor", "moderate": "Moderate", "serious": "Serious", "critical": "Critical",
}
# Rampa sequencial (claro->escuro): leitura correta tambem em impressao P&B,
# ao contrario de cores "status" nao-ordenadas.
_SEVERITY_COLORS = ["#f7c6b8", "#ee8f6e", "#d9532b", "#8f2d13"]


def _new_fig(figsize: tuple[float, float] = (8, 5)):
    fig, ax = plt.subplots(figsize=figsize, dpi=_DPI)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_color(_MUTED)
    ax.spines["bottom"].set_color(_MUTED)
    ax.tick_params(colors=_MUTED)
    return fig, ax


def _save(fig, out_path: Path) -> Path:
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(out_path, dpi=_DPI, facecolor="white")
    plt.close(fig)
    return out_path


def plot_severity_distribution(session: Session, run_id: int, out_path: Path) -> Path:
    """Nos de violations por nivel de severidade (minor -> critical).

    Suporta o objetivo "c" (classificar por severidade) e a hipotese do TCC
    (violacoes graves/criticas concentradas).
    """
    data = violations_by_impact(session, run_id)
    values = [data.get(k, 0) for k in _SEVERITY_ORDER]
    labels = [_SEVERITY_LABELS[k] for k in _SEVERITY_ORDER]

    fig, ax = _new_fig((6, 4.5))
    bars = ax.bar(labels, values, color=_SEVERITY_COLORS, width=0.6)
    ax.set_ylabel("Nos de DOM afetados")
    ax.set_title("Distribuicao das violacoes por nivel de severidade")
    ax.yaxis.grid(True, color=_GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    for bar, value in zip(bars, values, strict=True):
        ax.annotate(
            f"{value:,}".replace(",", "."), (bar.get_x() + bar.get_width() / 2, bar.get_height()),
            ha="center", va="bottom", fontsize=9, color="#0b0b0b",
        )
    return _save(fig, out_path)


def plot_top_rules(session: Session, run_id: int, out_path: Path, *, limit: int = 10) -> Path:
    """Regras do axe-core mais recorrentes, por % de sites afetados.

    Suporta o objetivo "d" (barreiras mais recorrentes).
    """
    rows = top_rules(session, run_id, limit=limit)
    rows = list(reversed(rows))  # maior no topo da barra horizontal
    labels = [r["rule_id"] for r in rows]
    values = [r["pct_sites"] for r in rows]

    fig, ax = _new_fig((8, 0.45 * len(rows) + 1.5))
    bars = ax.barh(labels, values, color=_BLUE, height=0.6)
    ax.set_xlabel("% dos sites avaliados com a violacao")
    ax.set_title(f"Top {len(rows)} regras do axe-core mais recorrentes")
    ax.xaxis.grid(True, color=_GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    ax.set_xlim(0, 100)
    for bar, value in zip(bars, values, strict=True):
        ax.annotate(
            f"{value:.1f}%", (bar.get_width(), bar.get_y() + bar.get_height() / 2),
            ha="left", va="center", fontsize=9, color="#0b0b0b", xytext=(4, 0),
            textcoords="offset points",
        )
    return _save(fig, out_path)


def plot_wcag_breakdown(session: Session, run_id: int, out_path: Path, *, limit: int = 12) -> Path:
    """Nos de violations agrupados por criterio de sucesso do WCAG 2.1.

    Suporta o objetivo "c" (classificar por criterio do WCAG). Camada de
    interpretacao curada (ver ADR-009 em docs/DECISIONS.md).
    """
    rows = wcag_breakdown(session, run_id)[:limit]
    rows = list(reversed(rows))
    labels = [f"{r['success_criterion']} ({r['level']})" for r in rows]
    values = [r["nodes"] for r in rows]

    fig, ax = _new_fig((8, 0.45 * len(rows) + 1.5))
    bars = ax.barh(labels, values, color=_BLUE, height=0.6)
    ax.set_xlabel("Nos de DOM afetados")
    ax.set_title("Violacoes por criterio de sucesso do WCAG 2.1")
    ax.xaxis.grid(True, color=_GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    max_val = max(values, default=0)
    for bar, value in zip(bars, values, strict=True):
        ax.annotate(
            f"{value:,}".replace(",", "."), (bar.get_width(), bar.get_y() + bar.get_height() / 2),
            ha="left", va="center", fontsize=9, color="#0b0b0b", xytext=(4, 0),
            textcoords="offset points",
        )
    ax.set_xlim(0, max_val * 1.12 if max_val else 1)
    return _save(fig, out_path)


_PRESENCE_LABELS = {
    "avaliado": "Avaliado",
    "sem_site_identificado": "Sem portal\nidentificado",
    "indisponivel": "Indisponivel\n(2 tentativas)",
    "bloqueio_acesso_automatizado": "Bloqueio ao\nacesso automatizado",
}


def plot_presence(session: Session, run_id: int, out_path: Path) -> Path:
    """Classificacao de presenca digital dos 224 municipios.

    Suporta o objetivo "a" (levantar/verificar portais, identificar ausencia
    de presenca digital). Situacoes transitorias (ver metrics/presence.py) sao
    somadas em "Pendente" -- devem chegar a zero antes da analise final.
    """
    report = presence_report(session, run_id)
    counts = report.counts
    labels = [*_PRESENCE_LABELS.values()]
    values = [counts[k] for k in _PRESENCE_LABELS]
    if report.pending:
        labels.append("Pendente\n(ver nota)")
        values.append(report.pending)

    fig, ax = _new_fig((7.5, 5))
    bars = ax.bar(labels, values, color=_BLUE, width=0.6)
    ax.set_ylabel("Numero de municipios")
    total = sum(counts.values())
    ax.set_title(f"Presenca digital dos portais municipais (N={total})")
    ax.yaxis.grid(True, color=_GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    for bar, value in zip(bars, values, strict=True):
        pct = 100 * value / total if total else 0
        ax.annotate(
            f"{value}\n({pct:.0f}%)", (bar.get_x() + bar.get_width() / 2, bar.get_height()),
            ha="center", va="bottom", fontsize=8.5, color="#0b0b0b",
        )
    return _save(fig, out_path)


def plot_violations_histogram(
    session: Session, run_id: int, out_path: Path, *, bins: int = 20
) -> Path:
    """Dispersao do numero de violations por portal avaliado com sucesso.

    Suporta o objetivo "e" (comparar resultados entre municipios): mostra se
    os problemas se concentram em poucos portais ou sao generalizados.
    """
    values = violations_per_site(session, run_id)

    fig, ax = _new_fig((7, 4.5))
    ax.hist(values, bins=bins, color=_BLUE, edgecolor="white", linewidth=0.5)
    if values:
        mean = sum(values) / len(values)
        median = sorted(values)[len(values) // 2]
        ax.axvline(mean, color="#d03b3b", linestyle="--", linewidth=1.2,
                    label=f"media = {mean:.0f}")
        ax.axvline(median, color="#0b0b0b", linestyle=":", linewidth=1.2,
                    label=f"mediana = {median}")
        ax.legend(frameon=False, fontsize=9)
    ax.set_xlabel("Numero de violations por portal")
    ax.set_ylabel("Numero de municipios")
    ax.set_title(f"Distribuicao de violations entre os portais avaliados (n={len(values)})")
    ax.yaxis.grid(True, color=_GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    return _save(fig, out_path)


def generate_all(session: Session, run_id: int, out_dir: Path) -> list[Path]:
    """Gera as 5 figuras do artigo para ``run_id`` em ``out_dir``. Retorna os caminhos."""
    out_dir = Path(out_dir)
    return [
        plot_severity_distribution(session, run_id, out_dir / f"run_{run_id}_severidade.png"),
        plot_top_rules(session, run_id, out_dir / f"run_{run_id}_top_regras.png"),
        plot_wcag_breakdown(session, run_id, out_dir / f"run_{run_id}_wcag.png"),
        plot_presence(session, run_id, out_dir / f"run_{run_id}_presenca.png"),
        plot_violations_histogram(session, run_id, out_dir / f"run_{run_id}_dispersao.png"),
    ]
