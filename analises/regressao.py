"""Recalcula os numeros do artigo a partir de ``dados/`` e compara com ``valores_artigo.json``.

Usa so o conjunto de dados derivado versionado (sem banco, sem rede). Termina
com codigo 1 se algum valor divergir.

    python analises/regressao.py
"""

from __future__ import annotations

import json
from collections import Counter, defaultdict

import numpy as np
from mesorregioes import (
    kruskal,
    perfis_por_portal,
    sensibilidade_fornecedores,
    sensibilidade_perfis,
)

from dados import DADOS, EXECUCAO_ESTABILIDADE, EXECUCAO_REFERENCIA, SAIDAS, Base, ler

ESPERADO = SAIDAS.parent / "valores_artigo.json"
LEITOR_DE_TELA = {"link-name", "button-name", "image-alt"}
REGRAS_TABELA_4 = ("color-contrast", "link-name", "button-name", "image-alt")


def calcular(base: Base) -> dict:
    v: dict = {}
    ids = base.analisadas(EXECUCAO_REFERENCIA)
    viol = [r for e in ids for r in base.violacoes.get(e, [])]
    regras = {e: base.regras_violadas(e) for e in ids}

    v["portais_avaliados"] = len(ids)
    v["portais_com_violacao"] = sum(1 for e in ids if regras[e])
    v["violacoes"] = len(viol)
    v["nos_afetados"] = sum(r["nos"] for r in viol)
    v["nos_graves"] = sum(r["nos"] for r in viol if r["impacto"] == "serious")
    v["nos_criticos"] = sum(r["nos"] for r in viol if r["impacto"] == "critical")
    v["regras_distintas"] = len({r["regra"] for r in viol})
    v["portais_com_violacao_critica"] = len(
        {r["avaliacao"] for r in viol if r["impacto"] == "critical"}
    )
    v["incomplete_itens"] = sum(len(base.incomplete.get(e, [])) for e in ids)
    v["incomplete_portais"] = sum(1 for e in ids if base.incomplete.get(e))

    portais_regra: Counter[str] = Counter()
    nos_regra: Counter[str] = Counter()
    for r in viol:
        portais_regra[r["regra"]] += 1
        nos_regra[r["regra"]] += r["nos"]
    principais = sorted(portais_regra, key=lambda k: (-portais_regra[k], k))[:6]
    v["regras_principais"] = {k: [portais_regra[k], nos_regra[k]] for k in principais}
    v["seis_regras_violacoes"] = sum(portais_regra[k] for k in principais)
    v["portais_leitor_de_tela"] = sum(1 for e in ids if regras[e] & LEITOR_DE_TELA)

    nos_criterio: Counter[str] = Counter()
    nivel_criterio: dict[str, str] = {}
    portais_nivel_a: set[str] = set()
    for r in viol:
        for tag in r["tags"]:
            c = base.criterios.get(tag)
            if c is None:
                continue
            nos_criterio[c["criterio"]] += r["nos"]
            nivel_criterio[c["criterio"]] = c["nivel"]
            if c["nivel"] == "A":
                portais_nivel_a.add(r["avaliacao"])
    v["nos_por_criterio"] = dict(nos_criterio.most_common(4))
    v["criterios_violados"] = len(nos_criterio)
    v["criterios_nivel_a"] = sum(1 for n in nivel_criterio.values() if n == "A")
    v["portais_nivel_a"] = len(portais_nivel_a)

    contagem = Counter(len(regras[e]) for e in ids)
    v["portais_3_a_6_regras"] = sum(contagem[n] for n in range(3, 7))
    combos = Counter(frozenset(regras[e]) for e in ids)
    v["combinacoes_distintas"] = len(combos)
    v["combinacao_mais_frequente"] = combos.most_common(1)[0][1]
    v["portais_combinacao_com_5_ou_mais"] = sum(n for n in combos.values() if n >= 5)
    home = [e for e in ids if base.avaliacoes[e]["titulo_pagina"] == "Home"]
    v["titulo_home"] = [len(home), Counter(frozenset(regras[e]) for e in home).most_common(1)[0][1]]

    meso, regras_meso, n_regras, n_nos = perfis_por_portal(base, ids)
    h, p, eta = kruskal(n_regras, meso)
    v["kruskal_h"], v["kruskal_p_menor_que"], v["eta2_h"] = round(h, 2), p, round(eta, 2)
    h_nos, p_nos, _ = kruskal(n_nos, meso)
    v["nos_kruskal_h"], v["nos_kruskal_p"] = round(h_nos, 2), round(p_nos, 2)
    n1, h1, p1, _ = sensibilidade_perfis(ids, meso, regras_meso, n_regras)
    v["sensibilidade_perfis"] = [n1, round(h1, 2), round(p1, 2)]
    _, (n2, h2, _, _) = sensibilidade_fornecedores(base, ids, meso, n_regras)
    v["sensibilidade_fornecedores"] = [len(ids) - n2, round(h2, 2)]

    grupos: dict[str, list[str]] = defaultdict(list)
    tipo: dict[str, str] = {}
    for e in ids:
        if e in base.creditos:
            grupos[base.creditos[e]["fornecedor"]].append(e)
            tipo[base.creditos[e]["fornecedor"]] = base.creditos[e]["tipo"]
    ordem = sorted(grupos, key=lambda f: (-len(grupos[f]), f))
    email = next(f for f in ordem if tipo[f] == "e-mail")
    v["creditos"] = {
        "paginas": sum(len(g) for g in grupos.values()),
        "maior": len(grupos[ordem[0]]),
        "maior_combinacoes": len({frozenset(regras[e]) for e in grupos[ordem[0]]}),
        "segunda_empresa": len(grupos[next(f for f in ordem[1:] if tipo[f] == "empresa")]),
        "email": len(grupos[email]),
        "email_combinacoes": len({frozenset(regras[e]) for e in grupos[email]}),
    }

    execucao = next(r for r in ler("execucoes.csv") if r["execucao"] == str(EXECUCAO_REFERENCIA))
    urls_ip = [int(r["urls"]) for r in base.enderecos_ip]
    v["ip"] = {
        "urls": int(execucao["alvos"]),
        "maior": max(urls_ip),
        "oito_maiores": sum(sorted(urls_ip, reverse=True)[:8]),
    }

    # Estabilidade (secao 5.5 do artigo): portais avaliados nas duas coletas. Passagem Franca
    # e Boqueirao entram na execucao 11 (exclusao manual so registrada na 9) e
    # ficam fora do par, como no artigo.
    est = base.analisadas(EXECUCAO_ESTABILIDADE)
    por_ibge = {base.avaliacoes[e]["ibge_code"]: e for e in est}
    pares = [
        (e, por_ibge[base.avaliacoes[e]["ibge_code"]])
        for e in ids
        if base.avaliacoes[e]["ibge_code"] in por_ibge
    ]
    seg = [b for _, b in pares]
    v["estabilidade"] = {
        "pareados": len(pares),
        "mesmo_conjunto": sum(1 for a, b in pares if regras[a] == base.regras_violadas(b)),
        "violacoes": sum(len(base.regras_violadas(b)) for b in seg),
        "nos": sum(base.nos(b) for b in seg),
        "regras": len(set().union(*(base.regras_violadas(b) for b in seg))),
        "nos_mudaram": sum(1 for a, b in pares if base.nos(a) != base.nos(b)),
        "dif_media_nos": round(
            float(np.mean([abs(base.nos(a) - base.nos(b)) for a, b in pares])), 1
        ),
        "pct": {
            r: round(100 * sum(1 for b in seg if r in base.regras_violadas(b)) / len(seg), 1)
            for r in REGRAS_TABELA_4
        },
    }
    v["_execucao_11_sem_parear"] = {
        "avaliacoes": len(est),
        "violacoes": sum(len(base.regras_violadas(b)) for b in est),
        "nos": sum(base.nos(b) for b in est),
    }
    return v


def comparar(obtido, esperado, caminho: str = "") -> list[str]:
    if isinstance(esperado, dict):
        erros: list[str] = []
        for chave, valor in esperado.items():
            if not chave.startswith("_"):
                erros += comparar(obtido.get(chave), valor, f"{caminho}{chave}.")
        return erros
    nome = caminho.rstrip(".")
    if nome.endswith("p_menor_que"):
        return (
            [] if obtido is not None and obtido < esperado else [f"{nome}: {obtido} >= {esperado}"]
        )
    ok = obtido is not None and (
        abs(obtido - esperado) < 1e-9 if isinstance(esperado, float) else obtido == esperado
    )
    return [] if ok else [f"{nome}: obtido {obtido}, esperado {esperado}"]


def main() -> None:
    obtido = calcular(Base.carregar())
    erros = comparar(obtido, json.loads(ESPERADO.read_text(encoding="utf-8")))
    origem = (DADOS / "ORIGEM.txt").read_text(encoding="utf-8").strip()
    texto = [
        origem,
        json.dumps(obtido, ensure_ascii=False, indent=1, default=float),
        "Resultado: "
        + ("todos os valores conferem" if not erros else f"{len(erros)} divergencia(s)"),
        *("  " + e for e in erros),
    ]
    SAIDAS.mkdir(exist_ok=True)
    (SAIDAS / "regressao.txt").write_text("\n".join(texto) + "\n", encoding="utf-8")
    print(texto[-1] if not erros else "\n".join(texto[-len(erros) - 1 :]))
    if erros:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
