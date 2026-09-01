"""Classificacao de excecoes do navegador em status tipados."""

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
