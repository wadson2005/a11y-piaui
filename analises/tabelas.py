"""Tabelas 1 a 4 e Figura 2 do artigo, a partir de ``dados/``.

Gera ``saidas/tabelas.md`` e ``saidas/figura2_criterios_wcag.png``.

    python analises/tabelas.py
"""

from __future__ import annotations

import statistics as st
from collections import Counter

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from regressao import calcular  # noqa: E402

from dados import EXECUCAO_REFERENCIA, SAIDAS, Base  # noqa: E402


def _br(x: float, casas: int = 1) -> str:
    return f"{x:,.{casas}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _int(x: int) -> str:
    return f"{x:,}".replace(",", ".")


def main() -> None:
    base = Base.carregar()
    v = calcular(base)
    ids = base.analisadas(EXECUCAO_REFERENCIA)
    n = len(ids)
    regras = [len(base.regras_violadas(e)) for e in ids]
    nos = [base.nos(e) for e in ids]
    L: list[str] = []

    L += [
        "## Tabela 1 - Indicadores gerais (n = 222)",
        "",
        "| Indicador | Valor |",
        "|---|---|",
        f"| Portais com ao menos uma violação | {v['portais_com_violacao']} "
        f"({_br(100 * v['portais_com_violacao'] / n)}%) |",
        f"| Violações (regra × portal) | {v['violacoes']} |",
        f"| Nós do DOM afetados | {_int(v['nos_afetados'])} |",
        f"| de impacto grave (serious) | {_int(v['nos_graves'])} |",
        f"| de impacto crítico (critical) | {_int(v['nos_criticos'])} |",
        f"| Regras distintas violadas | {v['regras_distintas']} |",
        f"| Portais com violação crítica | {v['portais_com_violacao_critica']} "
        f"({_br(100 * v['portais_com_violacao_critica'] / n)}%) |",
        f"| Violações por portal | média {_br(st.mean(regras), 2)}; mediana "
        f"{st.median(regras):g}; máximo {max(regras)} |",
        f"| Nós afetados por portal | média {_br(st.mean(nos))}; mediana "
        f"{_br(st.median(nos))}; máximo {max(nos)} |",
        f"| Itens incomplete | {v['incomplete_itens']}, em {v['incomplete_portais']} portais |",
        "",
    ]

    L += [
        "## Tabela 2 - Regras mais recorrentes",
        "",
        "| Regra | Portais | % | Nós |",
        "|---|---|---|---|",
    ]
    L += [
        f"| {r} | {p} | {_br(100 * p / n)} | {_int(nn)} |"
        for r, (p, nn) in v["regras_principais"].items()
    ]
    L.append("")

    L += [
        "## Tabela 3 - Violações por portal segundo a mesorregião",
        "",
        "| Mesorregião | Portais | Média | Mediana | Nós por portal (média) |",
        "|---|---|---|---|---|",
    ]
    por_meso: dict[str, list[str]] = {}
    for e in ids:
        por_meso.setdefault(base.municipio(e)["mesorregiao"], []).append(e)
    for meso, evs in sorted(
        por_meso.items(), key=lambda x: -st.mean(len(base.regras_violadas(e)) for e in x[1])
    ):
        r = [len(base.regras_violadas(e)) for e in evs]
        L.append(
            f"| {meso} | {len(evs)} | {_br(st.mean(r), 2)} | {st.median(r):g} | "
            f"{_br(st.mean(base.nos(e) for e in evs))} |"
        )
    L.append("")

    est = v["estabilidade"]
    L += [
        "## Tabela 4 - Coleta de referência e segunda coleta",
        "",
        "| Indicador | 19/10/2026 | 26/10/2026 |",
        "|---|---|---|",
        f"| Portais avaliados | {n} | {est['pareados']} |",
        f"| Violações | {v['violacoes']} | {est['violacoes']} |",
        f"| Nós afetados | {_int(v['nos_afetados'])} | {_int(est['nos'])} |",
        f"| Regras distintas | {v['regras_distintas']} | {est['regras']} |",
    ]
    for regra, pct in est["pct"].items():
        L.append(
            f"| {regra} (% dos portais) | "
            f"{_br(100 * v['regras_principais'][regra][0] / n)} | {_br(pct)} |"
        )
    L.append("")

    nos_crit: Counter[str] = Counter()
    nivel: dict[str, str] = {}
    for e in ids:
        for r in base.violacoes.get(e, []):
            for tag in r["tags"]:
                c = base.criterios.get(tag)
                if c:
                    nos_crit[c["criterio"]] += r["nos"]
                    nivel[c["criterio"]] = c["nivel"]
    L += [
        "## Figura 2 - Nós afetados por critério de sucesso",
        "",
        "| Critério | Nível | Nós |",
        "|---|---|---|",
    ]
    L += [f"| {c} | {nivel[c]} | {_int(k)} |" for c, k in nos_crit.most_common()]

    SAIDAS.mkdir(exist_ok=True)
    (SAIDAS / "tabelas.md").write_text("\n".join(L) + "\n", encoding="utf-8")

    itens = nos_crit.most_common()[::-1]
    fig, ax = plt.subplots(figsize=(7, 4.5))
    ax.barh([f"{c} ({nivel[c]})" for c, _ in itens], [k for _, k in itens], color="#2a78d6")
    for i, (_, k) in enumerate(itens):
        ax.text(k, i, f" {_int(k)}", va="center", fontsize=8)
    ax.set_xlabel("Nós do DOM afetados")
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(SAIDAS / "figura2_criterios_wcag.png", dpi=200)
    print(f"gravados {SAIDAS / 'tabelas.md'} e {SAIDAS / 'figura2_criterios_wcag.png'}")


if __name__ == "__main__":
    main()
