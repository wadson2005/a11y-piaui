"""Recalcula os numeros citados no artigo e compara com ``valores_artigo.json``.

Usa as consultas da propria ferramenta (``metrics.queries``) sempre que existem
e os demais scripts desta pasta para o restante. Termina com codigo 1 se algum
valor divergir. Requer o banco congelado e o log da coleta de referencia.
"""

from __future__ import annotations

import argparse
import json
import os
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from comum import (
    EXECUCAO_ESTABILIDADE,
    EXECUCAO_REFERENCIA,
    SAIDAS,
    Saida,
    abrir_banco,
    avaliacoes_analisadas,
    municipio_por_avaliacao,
    sha256,
    violacoes,
)
from creditos import fornecedores
from enderecos_ip import contar_por_ip
from mesorregioes import (
    kruskal,
    perfis_por_portal,
    sensibilidade_fornecedores,
    sensibilidade_perfis,
)
from sqlalchemy import select

from a11y_piaui.db.models import SiteEvaluation, WcagCriterion
from a11y_piaui.metrics.queries import run_summary, top_rules, violations_by_impact, wcag_breakdown

ESPERADO = Path(__file__).resolve().parent / "valores_artigo.json"
LEITOR_DE_TELA = {"link-name", "button-name", "image-alt"}


def calcular(session, log: Path) -> dict:
    v: dict = {}
    ids = avaliacoes_analisadas(session, EXECUCAO_REFERENCIA)
    resumo = run_summary(session, EXECUCAO_REFERENCIA)
    impacto = violations_by_impact(session, EXECUCAO_REFERENCIA)
    regras_viol = violacoes(session, ids)

    por_portal: dict[int, set[str]] = defaultdict(set)
    for r in regras_viol:
        por_portal[r.site_evaluation_id].add(r.rule_id)
    v["portais_avaliados"] = resumo.successful
    v["portais_com_violacao"] = resumo.sites_with_violations
    v["violacoes"] = resumo.total_violations
    v["nos_afetados"] = resumo.total_violation_nodes
    v["nos_graves"] = impacto.get("serious", 0)
    v["nos_criticos"] = impacto.get("critical", 0)
    v["regras_distintas"] = resumo.distinct_rules_violated
    v["portais_com_violacao_critica"] = len(
        {r.site_evaluation_id for r in regras_viol if r.impact == "critical"}
    )
    v["incomplete_itens"] = resumo.total_incomplete
    v["incomplete_portais"] = len(
        {e for e in ids if session.get(SiteEvaluation, e).incomplete_count}
    )
    principais = top_rules(session, EXECUCAO_REFERENCIA, limit=6)
    v["regras_principais"] = {
        r["rule_id"]: [r["sites_affected"], r["total_nodes"]] for r in principais
    }
    v["seis_regras_violacoes"] = sum(r["sites_affected"] for r in principais)
    v["portais_leitor_de_tela"] = sum(1 for e in ids if por_portal[e] & LEITOR_DE_TELA)

    criterios = wcag_breakdown(session, EXECUCAO_REFERENCIA)
    v["nos_por_criterio"] = {c["success_criterion"]: c["nodes"] for c in criterios[:4]}
    v["criterios_violados"] = len(criterios)
    v["criterios_nivel_a"] = sum(1 for c in criterios if c["level"] == "A")
    nivel = {c.axe_tag: c.level for c in session.scalars(select(WcagCriterion))}
    v["portais_nivel_a"] = len(
        {
            r.site_evaluation_id
            for r in regras_viol
            if any(nivel.get(t) == "A" for t in r.tags or [])
        }
    )

    contagem = Counter(len(por_portal[e]) for e in ids)
    v["portais_3_a_6_regras"] = sum(contagem[n] for n in range(3, 7))
    combos = Counter(frozenset(por_portal[e]) for e in ids)
    v["combinacoes_distintas"] = len(combos)
    v["combinacao_mais_frequente"] = combos.most_common(1)[0][1]
    v["portais_combinacao_com_5_ou_mais"] = sum(n for n in combos.values() if n >= 5)
    home = [e for e in ids if session.get(SiteEvaluation, e).page_title == "Home"]
    v["titulo_home"] = [
        len(home),
        Counter(frozenset(por_portal[e]) for e in home).most_common(1)[0][1],
    ]

    meso, regras, n_regras, n_nos = perfis_por_portal(session, ids)
    h, p, eta = kruskal(n_regras, meso)
    v["kruskal_h"], v["kruskal_p_menor_que"], v["eta2_h"] = round(h, 2), p, round(eta, 2)
    h_nos, p_nos, _ = kruskal(n_nos, meso)
    v["nos_kruskal_h"], v["nos_kruskal_p"] = round(h_nos, 2), round(p_nos, 2)
    n1, h1, p1, _ = sensibilidade_perfis(ids, meso, regras, n_regras)
    v["sensibilidade_perfis"] = [n1, round(h1, 2), round(p1, 2)]
    top3, (n2, h2, _, _) = sensibilidade_fornecedores(session, ids, meso, n_regras)
    v["sensibilidade_fornecedores"] = [len(ids) - n2, round(h2, 2)]

    lista = fornecedores(session, ids)
    combinacao = {e: frozenset(por_portal[e]) for e in ids}
    email = next(f for f in lista if f.e_email)
    v["creditos"] = {
        "paginas": len(set().union(*(f.avaliacoes for f in lista))),
        "maior": len(lista[0].avaliacoes),
        "maior_combinacoes": len({combinacao[e] for e in lista[0].avaliacoes}),
        "segunda_empresa": len(next(f for f in lista[1:] if not f.e_email).avaliacoes),
        "email": len(email.avaliacoes),
        "email_combinacoes": len({combinacao[e] for e in email.avaliacoes}),
    }

    run, por_ip = contar_por_ip(session, log)
    v["ip"] = {
        "urls": run.total_targets,
        "maior": por_ip[0][0],
        "oito_maiores": sum(n for n, _ in por_ip[:8]),
    }

    est_ids = avaliacoes_analisadas(session, EXECUCAO_ESTABILIDADE)
    mun_ref = {m.id: e for e, m in municipio_por_avaliacao(session, ids).items()}
    mun_est = {m.id: e for e, m in municipio_por_avaliacao(session, est_ids).items()}
    pares = [(mun_ref[m], mun_est[m]) for m in mun_ref if m in mun_est]
    est_regras: dict[int, set[str]] = defaultdict(set)
    est_nos: Counter[int] = Counter()
    for r in violacoes(session, est_ids):
        est_regras[r.site_evaluation_id].add(r.rule_id)
        est_nos[r.site_evaluation_id] += r.nodes_count
    ref_nos: Counter[int] = Counter()
    for r in regras_viol:
        ref_nos[r.site_evaluation_id] += r.nodes_count
    # Estabilidade como definida no artigo (secao 4.5): os portais avaliados nas
    # duas coletas. Passagem Franca e Boqueirao tiveram "sucesso" tecnico na
    # execucao 11 com a mesma pagina de erro/migracao, mas a exclusao manual so
    # foi registrada na execucao 9; por isso ficam fora do par, como no artigo.
    est_pares = [b for _, b in pares]
    v["estabilidade"] = {
        "pareados": len(pares),
        "mesmo_conjunto": sum(1 for a, b in pares if por_portal[a] == est_regras[b]),
        "violacoes": sum(len(est_regras[b]) for b in est_pares),
        "nos": sum(est_nos[b] for b in est_pares),
        "regras": len(set().union(*(est_regras[b] for b in est_pares))),
        "nos_mudaram": sum(1 for a, b in pares if ref_nos[a] != est_nos[b]),
        "dif_media_nos": round(float(np.mean([abs(ref_nos[a] - est_nos[b]) for a, b in pares])), 1),
        "pct": {
            r: round(100 * sum(1 for b in est_pares if r in est_regras[b]) / len(est_pares), 1)
            for r in ("color-contrast", "link-name", "button-name", "image-alt")
        },
    }
    # Informativo: o resumo da propria ferramenta para a execucao 11 inclui os
    # dois municipios indisponiveis (222 avaliacoes, sem exclusao manual nessa execucao).
    resumo_est = run_summary(session, EXECUCAO_ESTABILIDADE)
    v["_ferramenta_execucao_11"] = {
        "avaliacoes": resumo_est.successful,
        "violacoes": resumo_est.total_violations,
        "nos": resumo_est.total_violation_nodes,
    }
    return v


def comparar(obtido, esperado, caminho="") -> list[str]:
    if isinstance(esperado, dict):
        erros = []
        for chave, valor in esperado.items():
            if chave.startswith("_"):
                continue
            erros += comparar(obtido.get(chave), valor, f"{caminho}{chave}.")
        return erros
    if caminho.endswith("p_menor_que."):
        return (
            []
            if obtido is not None and obtido < esperado
            else [f"{caminho} {obtido} >= {esperado}"]
        )
    if isinstance(esperado, float):
        ok = obtido is not None and abs(obtido - esperado) < 1e-9
    else:
        ok = obtido == esperado
    return [] if ok else [f"{caminho.rstrip('.')}: obtido {obtido}, esperado {esperado}"]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--banco", default=os.environ.get("A11Y_BANCO_CONGELADO"))
    parser.add_argument("--log", required=True, help="logs/a11y_piaui.log da coleta")
    args = parser.parse_args()
    if not args.banco:
        parser.error("informe --banco")

    session = abrir_banco(args.banco)
    obtido = calcular(session, Path(args.log))
    erros = comparar(obtido, json.loads(ESPERADO.read_text(encoding="utf-8")))
    out = Saida(SAIDAS / "regressao.txt")
    out(f"SHA-256 do banco: {sha256(args.banco)}")
    out(json.dumps(obtido, ensure_ascii=False, indent=1, default=float))
    out(
        "Resultado: "
        + ("todos os valores conferem" if not erros else f"{len(erros)} divergencia(s)")
    )
    for e in erros:
        out("  " + e)
    out.fechar()
    if erros:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
