"""Carga da lista de referencia de municipios e URLs (``dados/municipios.csv``).

Permite montar o catalogo de um banco novo sem acessar o IBGE nem refazer a
descoberta: os municipios e as URLs vem da pesquisa de outubro de 2026. Cada
URL entra como confirmada manualmente, com a fonte registrada.
"""

from __future__ import annotations

import csv
from pathlib import Path

from sqlalchemy.orm import Session

from a11y_piaui.discovery.service import set_manual_url
from a11y_piaui.persistence.repositories import MunicipalityRepository

COLUNAS = ("ibge_code", "municipio", "slug", "microrregiao", "mesorregiao", "url_referencia")


def importar_referencia(session: Session, caminho: str | Path) -> tuple[int, int]:
    """Cria ou atualiza os municipios e confirma as URLs. Retorna (municipios, urls)."""
    caminho = Path(caminho)
    repo = MunicipalityRepository(session)
    municipios = urls = 0
    with caminho.open(encoding="utf-8", newline="") as fh:
        leitor = csv.DictReader(fh)
        faltando = set(COLUNAS) - set(leitor.fieldnames or ())
        if faltando:
            raise ValueError(f"{caminho.name} sem as colunas: {', '.join(sorted(faltando))}")
        for linha in leitor:
            repo.upsert_from_ibge(
                ibge_code=int(linha["ibge_code"]),
                name=linha["municipio"],
                slug=linha["slug"],
                microregion=linha["microrregiao"] or None,
                mesoregion=linha["mesorregiao"] or None,
            )
            municipios += 1
            url = linha["url_referencia"].strip()
            if url:
                session.flush()
                fonte = f"lista de referencia ({caminho.name})"
                set_manual_url(session, linha["slug"], url, note=fonte)
                urls += 1
    session.flush()
    return municipios, urls
