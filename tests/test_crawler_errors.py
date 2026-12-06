"""Classificacao de exceções do navegador em status tipados."""

from __future__ import annotations

import pytest

from a11y_piaui.crawler.errors import CrawlError, classify_exception, status_for_http
from a11y_piaui.enums import SiteEvaluationStatus


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ("net::ERR_NAME_NOT_RESOLVED at https://x", SiteEvaluationStatus.DNS_ERROR),
        ("net::ERR_CERT_DATE_INVALID", SiteEvaluationStatus.SSL_ERROR),
        ("net::ERR_CONNECTION_REFUSED", SiteEvaluationStatus.CONNECTION_ERROR),
        ("net::ERR_ABORTED; maybe blocked", SiteEvaluationStatus.BLOCKED),
        ("Timeout 30000ms exceeded", SiteEvaluationStatus.TIMEOUT),
        ("page.goto: Timeout 30000ms exceeded", SiteEvaluationStatus.TIMEOUT),
        ("net::ERR_TOO_MANY_REDIRECTS", SiteEvaluationStatus.HTTP_ERROR),
        ("Target page, context or browser has been closed", SiteEvaluationStatus.BROWSER_ERROR),
        ("something totally unexpected", SiteEvaluationStatus.UNKNOWN_ERROR),
    ],
)
def test_classify_por_mensagem(message, expected):
    err = classify_exception(RuntimeError(message))
    assert isinstance(err, CrawlError)
    assert err.status == expected


def test_timeout_error_builtin():
    assert classify_exception(TimeoutError()).status == SiteEvaluationStatus.TIMEOUT


def test_crawl_error_passthrough():
    original = CrawlError(SiteEvaluationStatus.SSL_ERROR, "x")
    assert classify_exception(original) is original


def test_status_for_http():
    assert status_for_http(200) == SiteEvaluationStatus.SUCCESS
    assert status_for_http(503) == SiteEvaluationStatus.HTTP_ERROR


def test_ssl_no_nome_do_host_nao_vira_ssl_error():
    exc = RuntimeError("Page.goto: net::ERR_CONNECTION_REFUSED at https://expired.badssl.com/")
    assert classify_exception(exc).status is SiteEvaluationStatus.CONNECTION_ERROR


def test_certificado_expirado_e_ssl_error():
    exc = RuntimeError("Page.goto: net::ERR_CERT_DATE_INVALID at https://x.pi.gov.br/")
    assert classify_exception(exc).status is SiteEvaluationStatus.SSL_ERROR


def test_crash_na_url_nao_vira_browser_error():
    exc = RuntimeError("Page.goto: net::ERR_NAME_NOT_RESOLVED at https://crashcourse.pi.gov.br/")
    assert classify_exception(exc).status is SiteEvaluationStatus.DNS_ERROR


async def test_load_homepage_tenta_todas_as_vezes_e_registra_attempts(monkeypatch):
    """Falha retryable deve esgotar nav_retries+1 tentativas e expor isso em
    CrawlError.attempts (bug: esse número se perdia e o banco sempre gravava 1,
    mesmo quando 3 tentativas de navegação haviam ocorrido)."""
    from a11y_piaui import config as cfg
    from a11y_piaui.crawler.page_loader import load_homepage

    monkeypatch.setenv("NAV_RETRIES", "2")
    monkeypatch.setenv("RETRY_BACKOFF_MS", "0")
    cfg.get_settings.cache_clear()
    settings = cfg.get_settings()

    calls = {"n": 0}

    class FakePage:
        async def goto(self, url, wait_until=None, timeout=None):  # noqa: ANN001
            calls["n"] += 1
            raise RuntimeError(f"Page.goto: net::ERR_CONNECTION_TIMED_OUT at {url}")

    with pytest.raises(CrawlError) as exc_info:
        await load_homepage(FakePage(), "https://exemplo.pi.gov.br/", settings)

    assert calls["n"] == settings.nav_retries + 1
    assert exc_info.value.status is SiteEvaluationStatus.TIMEOUT
    assert exc_info.value.attempts == settings.nav_retries + 1


class _LoadedPage:
    """Pagina que carrega com sucesso e devolve o título informado."""

    def __init__(self, title: str, status: int = 200) -> None:
        self._title = title
        self._status = status
        self.url = "https://exemplo.pi.gov.br/"
        self.goto_calls = 0

    async def goto(self, url, wait_until=None, timeout=None):  # noqa: ANN001
        self.goto_calls += 1
        return type("Resp", (), {"status": self._status})()

    async def wait_for_load_state(self, state, timeout=None):  # noqa: ANN001
        return None

    async def wait_for_timeout(self, ms):  # noqa: ANN001
        return None

    async def title(self) -> str:
        return self._title


@pytest.mark.parametrize(
    "title",
    ["Um momento, por favor…", "Just a moment...", "Attention Required! | Cloudflare",
     "  um momento, por favor"],
)
async def test_pagina_de_verificacao_anti_bot_vira_blocked_sem_retry(settings, title):
    from a11y_piaui.crawler.page_loader import load_homepage

    page = _LoadedPage(title, status=403)
    with pytest.raises(CrawlError) as exc_info:
        await load_homepage(page, page.url, settings)

    assert exc_info.value.status is SiteEvaluationStatus.BLOCKED
    assert exc_info.value.error_type == "bot_challenge"
    assert exc_info.value.http_status == 403
    assert page.goto_calls == 1


@pytest.mark.parametrize(
    "title",
    ["Prefeitura Municipal de Altos / PI", "Home", "", "Notícias: um momento histórico"],
)
async def test_titulo_comum_nao_e_confundido_com_verificacao(settings, title):
    from a11y_piaui.crawler.page_loader import load_homepage

    page = _LoadedPage(title)
    nav = await load_homepage(page, page.url, settings)
    assert nav.http_status == 200
