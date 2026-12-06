"""Os números do artigo saem do conjunto de dados versionado em dados/."""

from __future__ import annotations

import csv
import json
import re
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
pytest.importorskip("scipy")
sys.path.insert(0, str(RAIZ / "analises"))

import regressao  # noqa: E402

from dados import Base  # noqa: E402


def test_regressao_dos_numeros_do_artigo():
    obtido = regressao.calcular(Base.carregar())
    esperado = json.loads((RAIZ / "analises" / "valores_artigo.json").read_text(encoding="utf-8"))
    assert regressao.comparar(obtido, esperado) == []


def test_dados_versionados_sem_dados_pessoais_nem_html():
    padrao = re.compile(
        r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+\.[A-Za-z]{2,}"  # e-mail
        r"|\(\d{2}\)\s?\d{4,5}-?\d{4}"  # telefone
        r"|(?<![\w.-])\d{1,3}(?:\.\d{1,3}){3}(?![\w.])"  # endereço IP
        r"|<[a-z]+[\s>]"  # HTML
    )
    for caminho in (RAIZ / "dados").glob("*.csv"):
        with caminho.open(encoding="utf-8", newline="") as fh:
            for linha in csv.reader(fh):
                for valor in linha:
                    assert not padrao.search(valor), f"{caminho.name}: {valor[:80]}"
