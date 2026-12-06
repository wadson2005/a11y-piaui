"""Validação HTTP de URLs candidatas (com transporte mockado, sem rede)."""

from __future__ import annotations

import httpx
import pytest

from a11y_piaui.discovery.validator import validate_url
from a11y_piaui.enums import CheckStatus

HTML_PREFEITURA = (
    "<html><head><title>Prefeitura Municipal de Teste</title></head>"
    "<body><h1>Prefeitura de Teste</h1></body></html>"
)
HTML_CAMARA = (
    "<html><head><title>Câmara Municipal de Teste</title></head><body></body></html>"
)


def _transport(handler):
    return httpx.MockTransport(handler)


def test_ok_portal_de_prefeitura(settings):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, html=HTML_PREFEITURA)

    result = validate_url("https://teste.pi.gov.br", settings, transport=_transport(handler))
    assert result.status == CheckStatus.OK
    assert result.reachable is True
    assert result.looks_like_prefeitura is True
    assert result.is_camara is False
    assert result.page_title == "Prefeitura Municipal de Teste"


def test_detecta_camara(settings):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, html=HTML_CAMARA)

    result = validate_url("https://camarateste.pi.gov.br", settings, transport=_transport(handler))
    assert result.is_camara is True


def test_http_error(settings):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(404, html="<html><title>nao encontrado</title></html>")

    result = validate_url("https://teste.pi.gov.br", settings, transport=_transport(handler))
    assert result.status == CheckStatus.HTTP_ERROR
    assert result.http_status == 404


def test_dns_error(settings):
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("[Errno -2] Name or service not known")

    result = validate_url("https://naoexiste.pi.gov.br", settings, transport=_transport(handler))
    assert result.status == CheckStatus.DNS_ERROR
    assert result.reachable is False


def test_timeout(settings):
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectTimeout("timed out")

    result = validate_url("https://lento.pi.gov.br", settings, transport=_transport(handler))
    assert result.status == CheckStatus.TIMEOUT


def test_ssl_error_com_fallback_inseguro(settings):
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] == 1:
            raise httpx.ConnectError("SSL: CERTIFICATE_VERIFY_FAILED")
        return httpx.Response(200, html=HTML_PREFEITURA)

    result = validate_url("https://certexpirado.pi.gov.br", settings, transport=_transport(handler))
    assert result.reachable is True
    assert result.ssl_valid is False
    assert any("SSL" in n for n in result.notes)


def test_redirect_http_para_https(settings):
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.scheme == "http":
            return httpx.Response(301, headers={"Location": "https://teste.pi.gov.br/"})
        return httpx.Response(200, html=HTML_PREFEITURA)

    result = validate_url("http://teste.pi.gov.br", settings, transport=_transport(handler))
    assert result.status == CheckStatus.OK
    assert result.scheme_upgraded is True
    assert result.final_url.startswith("https://")


@pytest.mark.parametrize("scheme_input", ["teste.pi.gov.br", "https://teste.pi.gov.br"])
def test_normaliza_esquema_ausente(settings, scheme_input):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, html=HTML_PREFEITURA)

    result = validate_url(scheme_input, settings, transport=_transport(handler))
    assert result.url.startswith("https://")
