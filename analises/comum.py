"""Funcoes compartilhadas pelas analises do artigo.

As analises leem o banco em modo imutavel (``immutable=1``): nenhuma consulta
grava no arquivo, nem os arquivos auxiliares do modo WAL. A selecao das
avaliacoes e a mesma da ferramenta: a avaliacao final de cada municipio na
execucao e em suas repescagens (``final_evaluation_ids``), descartadas as
falhas e as exclusoes manuais (ADR-023).
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
import sys
import tempfile
from collections.abc import Iterator
from pathlib import Path

# A ferramenta configura o log ao importar seus modulos. Sem isto, rodar uma
# analise acrescentaria linhas a logs/a11y_piaui.log, que e evidencia da coleta.
os.environ.setdefault("LOG_DIR", str(Path(tempfile.gettempdir()) / "a11y_piaui_analises"))

from sqlalchemy import create_engine, select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from a11y_piaui.db.models import (  # noqa: E402
    Municipality,
    RawAxeResult,
    RuleResult,
    SiteEvaluation,
)
from a11y_piaui.enums import ResultGroup  # noqa: E402
from a11y_piaui.metrics.queries import _success_filter, final_evaluation_ids  # noqa: E402

EXECUCAO_REFERENCIA = 9  # 19/10/2026; a repescagem 10 entra pela cadeia de execucoes
EXECUCAO_ESTABILIDADE = 11  # 26/10/2026
SAIDAS = Path(__file__).resolve().parent / "saidas"
SAIDAS_PRIVADAS = SAIDAS / "privado"  # ignorada pelo Git


def argumentos(descricao: str) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=descricao)
    parser.add_argument(
        "--banco",
        default=os.environ.get("A11Y_BANCO_CONGELADO"),
        help="Caminho do banco congelado (ou variavel A11Y_BANCO_CONGELADO).",
    )
    args = parser.parse_args()
    if not args.banco or not Path(args.banco).is_file():
        parser.error("informe --banco com o caminho do banco congelado")
    return args


def abrir_banco(caminho: str | Path) -> Session:
    uri = Path(caminho).resolve().as_posix()
    engine = create_engine(f"sqlite+pysqlite:///file:{uri}?immutable=1&uri=true")
    return Session(engine)


def avaliacoes_analisadas(session: Session, run_id: int) -> list[int]:
    """Ids das avaliacoes que entram nas metricas da execucao ``run_id``."""
    finais = final_evaluation_ids(session, run_id)
    return sorted(
        session.scalars(
            select(SiteEvaluation.id).where(SiteEvaluation.id.in_(finais), _success_filter())
        )
    )


def municipio_por_avaliacao(session: Session, ids: list[int]) -> dict[int, Municipality]:
    rows = session.execute(
        select(SiteEvaluation.id, Municipality)
        .join(Municipality, Municipality.id == SiteEvaluation.municipality_id)
        .where(SiteEvaluation.id.in_(ids))
    ).all()
    return {ev_id: mun for ev_id, mun in rows}


def violacoes(session: Session, ids: list[int]) -> list[RuleResult]:
    return list(
        session.scalars(
            select(RuleResult).where(
                RuleResult.site_evaluation_id.in_(ids),
                RuleResult.result_group == ResultGroup.VIOLATIONS,
            )
        )
    )


def payloads(session: Session, ids: list[int]) -> Iterator[tuple[int, dict]]:
    """Resultado bruto do axe-core de cada avaliacao (armazenado no banco)."""
    rows = session.execute(
        select(RawAxeResult.site_evaluation_id, RawAxeResult.payload_gzip).where(
            RawAxeResult.site_evaluation_id.in_(ids)
        )
    )
    for ev_id, blob in rows:
        if blob:
            yield ev_id, json.loads(gzip.decompress(blob))


def html_dos_nos(payload: dict) -> Iterator[str]:
    for grupo in ("violations", "incomplete", "passes", "inapplicable"):
        for regra in payload.get(grupo, []):
            for no in regra.get("nodes", []):
                yield no.get("html", "")


class Saida:
    """Grava as linhas num arquivo de saida e, se ``eco``, tambem no terminal."""

    def __init__(self, caminho: Path, *, eco: bool = True) -> None:
        caminho.parent.mkdir(parents=True, exist_ok=True)
        self._arquivo = caminho.open("w", encoding="utf-8", newline="\n")
        self._eco = eco

    def __call__(self, *partes: object) -> None:
        linha = " ".join(str(p) for p in partes)
        if self._eco:
            print(linha)
        self._arquivo.write(linha + "\n")

    def fechar(self) -> None:
        self._arquivo.close()


def sha256(caminho: str | Path) -> str:
    h = hashlib.sha256()
    with Path(caminho).open("rb") as fh:
        for bloco in iter(lambda: fh.read(1 << 20), b""):
            h.update(bloco)
    return h.hexdigest()


if __name__ == "__main__":  # pragma: no cover
    sys.exit("modulo de apoio; execute os scripts desta pasta")
