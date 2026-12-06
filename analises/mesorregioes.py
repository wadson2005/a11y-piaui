"""Comparação entre mesorregiões: Kruskal-Wallis, tamanho de efeito e sensibilidade.

Corresponde a seção 5.4 do artigo. A variável principal e o número de regras
violadas por portal; o número de nos afetados e testado da mesma forma.

- ``scipy.stats.kruskal`` aplica a correção para empates.
- eta2_H = (H - k + 1) / (n - k) (Tomczak; Tomczak, 2014).
- Como H e calculado sobre postos, eta2_H coincide com o epsilon2 ajustado de
  uma ANOVA sobre os postos; o script confere essa identidade.
- Sensibilidade 1: uma única observação por combinação idêntica de regras
  violadas em cada mesorregião. Muda a unidade de análise (perfis, não portais)
  e, portanto, não substitui o teste original.
- Sensibilidade 2: sem os portais com credito dos tres fornecedores mais
  frequentes (``dados/creditos_desenvolvedor.csv``). Perfil idêntico não é o
  mesmo que fornecedor.
"""

from __future__ import annotations

import itertools
from collections import Counter

import numpy as np
from scipy import stats

from dados import EXECUCAO_REFERENCIA, SAIDAS, Base

SEMENTE_PERMUTACAO = 20261106
PERMUTACOES = 20_000


def kruskal(valores: np.ndarray, grupos: np.ndarray) -> tuple[float, float, float]:
    nomes = sorted(set(grupos))
    h, p = stats.kruskal(*[valores[grupos == g] for g in nomes])
    n, k = len(valores), len(nomes)
    return h, p, (h - k + 1) / (n - k)


def perfis_por_portal(base: Base, ids: list[str]):
    """Mesorregiao, regras violadas e nos afetados de cada avaliação, na ordem de ``ids``."""
    regras = {e: base.regras_violadas(e) for e in ids}
    meso = np.array([base.municipio(e)["mesorregiao"] for e in ids])
    return (
        meso,
        regras,
        np.array([len(regras[e]) for e in ids]),
        np.array([base.nos(e) for e in ids]),
    )


def sensibilidade_perfis(ids, meso, regras, n_regras):
    """Uma observação por combinação idêntica de regras em cada mesorregião."""
    vistos, indices = set(), []
    for i, e in enumerate(ids):
        chave = (frozenset(regras[e]), meso[i])
        if chave not in vistos:
            vistos.add(chave)
            indices.append(i)
    return (len(indices), *kruskal(n_regras[indices], meso[indices]))


def sensibilidade_fornecedores(base: Base, ids, meso, n_regras):
    """Sem os portais com credito dos tres fornecedores mais frequentes."""
    por_fornecedor = Counter(base.creditos[e]["fornecedor"] for e in ids if e in base.creditos)
    top3 = [f for f, _ in sorted(por_fornecedor.items(), key=lambda x: (-x[1], x[0]))[:3]]
    excluir = {e for e in ids if e in base.creditos and base.creditos[e]["fornecedor"] in top3}
    resto = [i for i, e in enumerate(ids) if e not in excluir]
    return [(f, por_fornecedor[f]) for f in top3], (
        len(resto),
        *kruskal(n_regras[resto], meso[resto]),
    )


def main() -> None:
    base = Base.carregar()
    ids = base.analisadas(EXECUCAO_REFERENCIA)
    meso, regras, n_regras, n_nos = perfis_por_portal(base, ids)
    n, k = len(ids), len(set(meso))

    linhas: list[str] = []

    def out(*partes: object) -> None:
        linha = " ".join(str(p) for p in partes)
        print(linha)
        linhas.append(linha)

    out(f"Portais (n): {n}; mesorregioes (k): {k}")
    out("Mesorregiao | portais | media regras | mediana regras | media nos")
    for g in sorted(set(meso), key=lambda g: -n_regras[meso == g].mean()):
        sel = meso == g
        out(
            f"{g} | {sel.sum()} | {n_regras[sel].mean():.2f} | {np.median(n_regras[sel]):g} | "
            f"{n_nos[sel].mean():.1f}"
        )

    h, p, eta = kruskal(n_regras, meso)
    out(
        f"\nRegras violadas: H = {h:.4f}; gl = {k - 1}; p = {p:.6f}; eta2_H = {eta:.4f}; "
        f"epsilon2 = H/(n-1) = {h / (n - 1):.4f}"
    )
    h_nos, p_nos, eta_nos = kruskal(n_nos, meso)
    out(f"Nos afetados:    H = {h_nos:.4f}; p = {p_nos:.6f}; eta2_H = {eta_nos:.4f}")

    postos = stats.rankdata(n_regras)
    sqt = ((postos - postos.mean()) ** 2).sum()
    sqe = sum(
        (meso == g).sum() * (postos[meso == g].mean() - postos.mean()) ** 2 for g in set(meso)
    )
    eps_ajustado = (sqe - (k - 1) * (sqt - sqe) / (n - k)) / sqt
    out(
        f"Conferencia: (n-1)*SQentre/SQtotal dos postos = {(n - 1) * sqe / sqt:.4f} (= H); "
        f"epsilon2 ajustado da ANOVA de postos = {eps_ajustado:.4f} (= eta2_H)"
    )
    empates = Counter(n_regras.tolist())
    out(
        f"Valores distintos: {len(empates)}; fator de correcao de empates = "
        f"{1 - sum(t**3 - t for t in empates.values()) / (n**3 - n):.4f}"
    )

    rng = np.random.default_rng(SEMENTE_PERMUTACAO)
    maiores = sum(kruskal(n_regras, rng.permutation(meso))[0] >= h for _ in range(PERMUTACOES))
    out(
        f"Permutacao ({PERMUTACOES} rearranjos, semente {SEMENTE_PERMUTACAO}): "
        f"p = {(maiores + 1) / (PERMUTACOES + 1):.5f}"
    )
    levene = stats.levene(*[n_regras[meso == g] for g in sorted(set(meso))], center="median")
    out(f"Levene (mediana): estatistica = {levene.statistic:.3f}; p = {levene.pvalue:.3f}")

    nomes = sorted(set(meso))
    pares = list(itertools.combinations(nomes, 2))
    out("\nComparacoes par a par (Mann-Whitney; Bonferroni), nao citadas no artigo:")
    for a, b in pares:
        _, pp = stats.mannwhitneyu(n_regras[meso == a], n_regras[meso == b])
        out(f"  {a} x {b}: p = {pp:.5f}; p ajustado = {min(1, pp * len(pares)):.5f}")

    n1, h1, p1, eta1 = sensibilidade_perfis(ids, meso, regras, n_regras)
    out(
        f"\nSensibilidade 1 - uma observacao por combinacao de regras em cada mesorregiao: "
        f"n = {n1}; H = {h1:.4f}; p = {p1:.4f}; eta2_H = {eta1:.4f}"
    )
    top3, (n2, h2, p2, eta2) = sensibilidade_fornecedores(base, ids, meso, n_regras)
    rotulos = ", ".join(f"{f} ({n})" for f, n in top3)
    out(
        f"Sensibilidade 2 - sem os portais de {rotulos}: "
        f"n = {n2}; H = {h2:.4f}; p = {p2:.6f}; eta2_H = {eta2:.4f}"
    )
    SAIDAS.mkdir(exist_ok=True)
    (SAIDAS / "mesorregioes.txt").write_text("\n".join(linhas) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
