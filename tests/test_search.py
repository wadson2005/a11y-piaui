"""Blocklist e normalizacao de URLs de busca."""

from __future__ import annotations

import pytest

from a11y_piaui.discovery.search import SearchHit, is_blocked, prefer_official, to_homepage


@pytest.mark.parametrize(
    "url",
    [
        "https://sitesmunicipais.com.br/prefeituras/pi/aroazes/",
        "https://www.sitesmunicipais.com.br/x",
        "https://previapmcampinasdopiaui.cr2site.com/",
        "https://facebook.com/prefeitura",
        "https://pt.wikipedia.org/wiki/Teresina",
    ],
)
def test_is_blocked_true(url):
    assert is_blocked(url) is True


@pytest.mark.parametrize(
    "url",
    [
        "https://teresina.pi.gov.br",
        "https://saofranciscodopiaui.pi.gov.br/transparencia",
        "https://prefeitura.example.gov.br",
    ],
)
def test_is_blocked_false(url):
    assert is_blocked(url) is False


@pytest.mark.parametrize(
    ("entrada", "esperado"),
    [
        ("https://x.pi.gov.br/transparencia", "https://x.pi.gov.br/"),
        ("http://x.pi.gov.br/a/b/c?q=1#frag", "http://x.pi.gov.br/"),
        ("https://x.pi.gov.br/", "https://x.pi.gov.br/"),
        ("https://x.pi.gov.br", "https://x.pi.gov.br/"),
        ("x.pi.gov.br/portalnoticias", "https://x.pi.gov.br/"),
        ("https://transparencia.corrente.pi.gov.br/corrente/portalnoticias/x",
         "https://transparencia.corrente.pi.gov.br/"),
    ],
)
def test_to_homepage(entrada, esperado):
    assert to_homepage(entrada) == esperado


def test_prefer_official_ordena_pi_gov_br_primeiro():
    hits = [
        SearchHit("https://algo.com.br/x", "t", 1, "q"),
        SearchHit("https://y.pi.gov.br/z", "t", 2, "q"),
        SearchHit("https://w.gov.br/", "t", 3, "q"),
    ]
    ordered = prefer_official(hits)
    assert ordered[0].url == "https://y.pi.gov.br/z"
    assert ordered[-1].url == "https://algo.com.br/x"
