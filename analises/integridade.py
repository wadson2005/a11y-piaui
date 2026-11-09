"""Integridade dos dados: resultado bruto x normalizado x resumo.

Para cada avaliacao bem-sucedida das execucoes 9, 10 e 11, confere se:
- as contagens das tabelas normalizadas (regras violadas, nos afetados,
  itens incomplete) sao iguais as do resultado bruto do axe-core;
- os campos de resumo de ``site_evaluations`` sao iguais as tabelas normalizadas;
- a versao do axe-core registrada no resultado e 4.10.2;
- as tags executadas foram wcag2a, wcag2aa, wcag21a e wcag21aa.
Nao e um numero do artigo; e uma verificacao de consistencia do banco.
"""

from __future__ import annotations

from collections import Counter

from comum import SAIDAS, Saida, abrir_banco, argumentos, payloads, sha256
from sqlalchemy import func, select

from a11y_piaui.db.models import RuleResult, SiteEvaluation
from a11y_piaui.enums import ResultGroup, SiteEvaluationStatus

EXECUCOES = (9, 10, 11)
TAGS = {"wcag2a", "wcag2aa", "wcag21a", "wcag21aa"}
VERSAO_AXE = "4.10.2"


def main() -> None:
    args = argumentos(__doc__.splitlines()[0])
    session = abrir_banco(args.banco)
    avaliacoes = {
        ev.id: ev
        for ev in session.scalars(
            select(SiteEvaluation).where(
                SiteEvaluation.run_id.in_(EXECUCOES),
                SiteEvaluation.status == SiteEvaluationStatus.SUCCESS,
            )
        )
    }
    normalizado: dict[tuple[int, ResultGroup], tuple[int, int]] = {
        (ev_id, grupo): (regras, nos)
        for ev_id, grupo, regras, nos in session.execute(
            select(
                RuleResult.site_evaluation_id,
                RuleResult.result_group,
                func.count(),
                func.coalesce(func.sum(RuleResult.nodes_count), 0),
            )
            .where(RuleResult.site_evaluation_id.in_(list(avaliacoes)))
            .group_by(RuleResult.site_evaluation_id, RuleResult.result_group)
        )
    }

    divergencias: Counter[str] = Counter()
    conferidas = 0
    for ev_id, payload in payloads(session, list(avaliacoes)):
        conferidas += 1
        ev = avaliacoes[ev_id]
        bruto_v = len(payload.get("violations", []))
        bruto_n = sum(len(r.get("nodes", [])) for r in payload.get("violations", []))
        bruto_i = len(payload.get("incomplete", []))
        norm_v, norm_n = normalizado.get((ev_id, ResultGroup.VIOLATIONS), (0, 0))
        norm_i, _ = normalizado.get((ev_id, ResultGroup.INCOMPLETE), (0, 0))
        if (bruto_v, bruto_n, bruto_i) != (norm_v, norm_n, norm_i):
            divergencias["normalizado diferente do bruto"] += 1
        if (ev.violations_count, ev.violation_nodes_count, ev.incomplete_count) != (
            norm_v,
            norm_n,
            norm_i,
        ):
            divergencias["resumo diferente do normalizado"] += 1
        if payload.get("testEngine", {}).get("version") != VERSAO_AXE:
            divergencias["versao do axe-core"] += 1
        tags = set(payload.get("toolOptions", {}).get("runOnly", {}).get("values", []))
        if tags != TAGS:
            divergencias["tags executadas"] += 1

    out = Saida(SAIDAS / "integridade.txt")
    out(f"SHA-256 do banco: {sha256(args.banco)}")
    out(
        f"Avaliacoes bem-sucedidas nas execucoes {EXECUCOES}: {len(avaliacoes)}; "
        f"com resultado bruto conferido: {conferidas}"
    )
    out(f"Divergencias: {dict(divergencias) or 'nenhuma'}")
    out.fechar()
    if divergencias or conferidas != len(avaliacoes):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
