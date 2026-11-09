"""Leitura do conjunto de dados derivado (``dados/*.csv``).

Nao depende do banco nem da ferramenta: so da biblioteca padrao. As avaliacoes
que entram nas metricas de uma execucao estao marcadas na coluna
``nas_metricas_da_execucao`` (mesma selecao da ferramenta: avaliacao final de
cada municipio na execucao e nas repescagens, sem falhas nem exclusoes manuais).
"""

from __future__ import annotations

import csv
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

DADOS = Path(__file__).resolve().parents[1] / "dados"
EXECUCAO_REFERENCIA = 9  # 19/10/2026, com a repescagem 10
EXECUCAO_ESTABILIDADE = 11  # 26/10/2026
SAIDAS = Path(__file__).resolve().parent / "saidas"


def ler(nome: str, pasta: Path = DADOS) -> list[dict[str, str]]:
    with (pasta / nome).open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


@dataclass
class Base:
    """Tabelas do conjunto derivado, com indices usados pelas analises."""

    municipios: dict[str, dict] = field(default_factory=dict)  # por ibge_code
    avaliacoes: dict[str, dict] = field(default_factory=dict)  # por id da avaliacao
    violacoes: dict[str, list[dict]] = field(default_factory=lambda: defaultdict(list))
    incomplete: dict[str, list[dict]] = field(default_factory=lambda: defaultdict(list))
    criterios: dict[str, dict] = field(default_factory=dict)  # por tag do axe
    creditos: dict[str, dict] = field(default_factory=dict)  # por id da avaliacao
    enderecos_ip: list[dict] = field(default_factory=list)

    @classmethod
    def carregar(cls, pasta: Path = DADOS) -> Base:
        b = cls()
        b.municipios = {m["ibge_code"]: m for m in ler("municipios.csv", pasta)}
        b.avaliacoes = {a["avaliacao"]: a for a in ler("avaliacoes.csv", pasta)}
        for r in ler("regras.csv", pasta):
            r["nos"] = int(r["nos"])
            r["tags"] = r["tags"].split(";") if r["tags"] else []
            destino = b.violacoes if r["grupo"] == "violations" else b.incomplete
            destino[r["avaliacao"]].append(r)
        b.criterios = {c["tag_axe"]: c for c in ler("criterios_wcag.csv", pasta)}
        b.creditos = {c["avaliacao"]: c for c in ler("creditos_desenvolvedor.csv", pasta)}
        b.enderecos_ip = ler("enderecos_ip.csv", pasta)
        return b

    def analisadas(self, execucao: int) -> list[str]:
        """Ids das avaliacoes que entram nas metricas da execucao, em ordem."""
        alvo = str(execucao)
        return sorted(
            (a for a, v in self.avaliacoes.items() if v["nas_metricas_da_execucao"] == alvo),
            key=int,
        )

    def municipio(self, avaliacao: str) -> dict:
        return self.municipios[self.avaliacoes[avaliacao]["ibge_code"]]

    def regras_violadas(self, avaliacao: str) -> set[str]:
        return {r["regra"] for r in self.violacoes.get(avaliacao, [])}

    def nos(self, avaliacao: str) -> int:
        return sum(r["nos"] for r in self.violacoes.get(avaliacao, []))
