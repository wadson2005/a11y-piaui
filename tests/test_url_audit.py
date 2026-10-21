"""Triagem das URLs do catalogo (discovery/url_audit.py). Sem rede."""

from __future__ import annotations

import pytest

from a11y_piaui.discovery.url_audit import (
    Risk,
    assess,
    cnpj_is_valid,
    extract_cnpjs,
    flag_duplicates,
    write_csv,
)
from a11y_piaui.discovery.validator import UrlValidation
from a11y_piaui.enums import CheckStatus

NAMES = ["Campinas do Piauí", "São José do Peixe", "Cocal", "Cocal dos Alves", "Corrente"]


def _page(title: str, body: str = "", *, url: str = "https://x.pi.gov.br/", status: int = 200):
    return UrlValidation(
        url=url, status=CheckStatus.OK, reachable=status < 500, http_status=status,
        final_url=url, page_title=title,
        html=f"<html><head><title>{title}</title></head><body>{body}</body></html>",
    )


def _assess(name: str, validation, url: str | None = None):
    url = url or (validation.final_url if validation else None)
    return assess("slug", name, url, "lote", validation, [n for n in NAMES if n != name])


@pytest.mark.parametrize(
    ("cnpj", "valid"),
    [("06.553.978/0001-67", True), ("06.553.978/0001-68", False),
     ("11.111.111/1111-11", False), ("123", False)],
)
def test_cnpj_digitos_verificadores(cnpj, valid):
    assert cnpj_is_valid(cnpj) is valid


def test_extract_cnpjs_ignora_invalidos_e_repetidos():
    html = "CNPJ 06.553.978/0001-67 ... 06.553.978/0001-67 ... 11.111.111/1111-11"
    assert extract_cnpjs(html) == ["06.553.978/0001-67"]


def test_portal_correto_tem_risco_baixo():
    v = _page("Início — Prefeitura Municipal de Campinas do Piauí",
              "CNPJ 06.553.978/0001-67", url="https://campinasdopiaui.pi.gov.br/")
    row = _assess("Campinas do Piauí", v)
    assert row.reasons == []
    assert row.risk is Risk.BAIXO
    assert row.cnpjs == ["06.553.978/0001-67"]


def test_portal_do_vizinho_e_risco_alto():
    """Caso real: URL de Campinas do Piaui apontava para Sao Jose do Peixe."""
    v = _page("Prefeitura Municipal de São José do Peixe", "Prefeitura de São José do Peixe",
              url="http://saojosedopeixe.pi.gov.br/")
    row = _assess("Campinas do Piauí", v)
    assert row.risk is Risk.ALTO
    assert row.other_municipality_in_title == "São José do Peixe"
    assert {"titulo_cita_outro_municipio", "nome_ausente_da_pagina",
            "nome_ausente_do_dominio", "sem_https"} <= set(row.reasons)


def test_nome_contido_em_outro_municipio_e_detectado():
    v = _page("Prefeitura de Cocal dos Alves", "Cocal dos Alves", url="https://cocal.pi.gov.br/")
    row = _assess("Cocal", v)
    assert row.other_municipality_in_title == "Cocal dos Alves"
    assert row.risk is Risk.ALTO


def test_portal_legitimo_de_nome_mais_longo_nao_e_confundido():
    v = _page("Prefeitura de Cocal dos Alves", "Cocal dos Alves",
              url="https://cocaldosalves.pi.gov.br/")
    assert _assess("Cocal dos Alves", v).other_municipality_in_title is None


def test_nome_sem_sufixo_do_piaui_e_aceito():
    v = _page("Prefeitura de Campinas", "Campinas", url="https://campinasdopiaui.pi.gov.br/")
    row = _assess("Campinas do Piauí", v)
    assert "nome_ausente_do_titulo" not in row.reasons


@pytest.mark.parametrize(
    "title", ["Acesso Indisponível - Unidade Gestora", "Prefeitura de Cocal | Site em migração"],
)
def test_pagina_de_erro_ou_provisoria_e_risco_alto(title):
    row = _assess("Cocal", _page(title, "Cocal", url="https://cocal.pi.gov.br/"))
    assert "pagina_erro_ou_provisoria" in row.reasons
    assert row.risk is Risk.ALTO


def test_subdominio_de_transparencia_por_http():
    v = _page("GOVERNO MUNICIPAL DE CORRENTE", "Corrente",
              url="http://transparencia.corrente.pi.gov.br/corrente/portalnoticias")
    row = _assess("Corrente", v)
    assert {"subdominio_transparencia", "sem_https"} <= set(row.reasons)
    assert row.risk is Risk.MEDIO


def test_inacessivel_e_http_erro():
    assert _assess("Cocal", None, url="https://cocal.pi.gov.br/").reasons == ["inacessivel"]
    row = _assess("Cocal", _page("Not Found", "", url="https://cocal.pi.gov.br/", status=404))
    assert "http_erro" in row.reasons


def test_titulo_repetido_sem_nome_e_cnpj_repetido():
    a = _assess("Cocal", _page("Home", "Cocal 06.553.978/0001-67", url="https://cocal.pi.gov.br/"))
    b = _assess("Corrente", _page("Home", "Corrente 06.553.978/0001-67",
                                  url="https://corrente.pi.gov.br/"))
    a.slug, b.slug = "cocal", "corrente"
    flag_duplicates([a, b])
    assert a.title_shared_with == ["corrente"]
    assert "titulo_repetido_em_outro_municipio" in b.reasons
    assert a.cnpj_shared_with == ["corrente"]
    assert a.risk is Risk.MEDIO


def test_write_csv_tem_colunas_para_conferencia(tmp_path):
    row = _assess("Cocal", _page("Prefeitura de Cocal", "Cocal", url="https://cocal.pi.gov.br/"))
    out = write_csv([row], tmp_path / "a.csv")
    header = out.read_text(encoding="utf-8-sig").splitlines()[0].split(";")
    assert header[0] == "risco"
    assert header[-3:] == ["conferido", "decisao", "observacao"]


def test_entidades_html_e_apostrofo_nao_geram_falso_positivo():
    v = _page("PREFEITURA MUNICIPAL DE S&Atilde;O JOS&Eacute; DO PEIXE",
              "S&Atilde;O JOS&Eacute; DO PEIXE", url="https://saojosedopeixe.pi.gov.br/")
    row = _assess("São José do Peixe", v)
    assert "nome_ausente_do_titulo" not in row.reasons
    assert row.title == "PREFEITURA MUNICIPAL DE SÃO JOSÉ DO PEIXE"

    apostrophe = UrlValidation(
        url="https://olhodaguadopiaui.pi.gov.br", status=CheckStatus.OK, reachable=True,
        http_status=200, final_url="https://olhodaguadopiaui.pi.gov.br",
        page_title="Prefeitura de Olho D&#039; Água do Piauí", html="Olho D' Água do Piauí",
    )
    row = assess("olho", "Olho D'Água do Piauí", apostrophe.url, "lote", apostrophe, NAMES)
    assert not {"nome_ausente_do_titulo", "nome_ausente_da_pagina"} & set(row.reasons)


def test_inacessivel_registra_o_erro():
    v = UrlValidation(url="https://cocal.pi.gov.br/", status=CheckStatus.TIMEOUT,
                      error="ConnectTimeout: timed out")
    row = _assess("Cocal", v, url="https://cocal.pi.gov.br/")
    assert row.reasons == ["inacessivel"]
    assert row.error == "ConnectTimeout: timed out"


@pytest.mark.parametrize(
    ("name", "host"),
    [("Lagoa do Barro do Piauí", "https://lagoadobarro.pi.gov.br/"),
     ("Morro do Chapéu do Piauí", "https://morrodochapeu.pi.gov.br/"),
     ("São João do Arraial", "https://saojoaodoarraial.pi.gov.br/")],
)
def test_nome_no_dominio_sem_sufixo_ou_com_conectivos(name, host):
    v = _page(f"Prefeitura de {name}", name, url=host)
    assert "nome_ausente_do_dominio" not in _assess(name, v).reasons
