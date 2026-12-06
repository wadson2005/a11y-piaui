"""Taxonomia de falhas de acesso e classificação a partir de exceções.

O crawler nunca deixa uma exceção crua escapar: toda falha vira um
``CrawlError`` tipado, que a persistência grava como ``SiteEvaluationStatus``.
"""

from __future__ import annotations

import re

from a11y_piaui.enums import SiteEvaluationStatus


class CrawlError(Exception):
    """Falha de acesso classificada a um portal."""

    def __init__(
        self,
        status: SiteEvaluationStatus,
        message: str,
        *,
        error_type: str | None = None,
        http_status: int | None = None,
    ) -> None:
        super().__init__(message)
        self.status = status
        self.error_type = error_type or status.value
        self.http_status = http_status
        self.message = message


# padrão de mensagem do Chromium/Playwright -> status
_NET_PATTERNS: list[tuple[re.Pattern[str], SiteEvaluationStatus]] = [
    (re.compile(r"ERR_NAME_NOT_RESOLVED|ERR_NAME_RESOLUTION_FAILED|getaddrinfo", re.I),
     SiteEvaluationStatus.DNS_ERROR),
    # Somente códigos de erro (case-sensitive): um padrão genérico como "SSL" casava
    # com a URL da mensagem (ex.: "...badssl.com") e classificava errado.
    (re.compile(r"net::ERR_CERT_\w+|net::ERR_SSL_\w+|net::ERR_BAD_SSL_\w+|"
                r"CERTIFICATE_VERIFY_FAILED|SSLError"),
     SiteEvaluationStatus.SSL_ERROR),
    (re.compile(r"ERR_CONNECTION_REFUSED|ERR_CONNECTION_RESET|ERR_CONNECTION_CLOSED|"
                r"ERR_CONNECTION_FAILED|ERR_ADDRESS_UNREACHABLE|ERR_NETWORK|"
                r"ERR_TUNNEL_CONNECTION_FAILED|ERR_PROXY_CONNECTION_FAILED", re.I),
     SiteEvaluationStatus.CONNECTION_ERROR),
    (re.compile(r"ERR_ABORTED|ERR_BLOCKED_BY|ERR_ACCESS_DENIED|ERR_HTTP2_PROTOCOL", re.I),
     SiteEvaluationStatus.BLOCKED),
    (re.compile(r"ERR_TIMED_OUT|ERR_CONNECTION_TIMED_OUT|Timeout .* exceeded|"
                r"page\.goto: Timeout", re.I),
     SiteEvaluationStatus.TIMEOUT),
    (re.compile(r"ERR_TOO_MANY_REDIRECTS", re.I), SiteEvaluationStatus.HTTP_ERROR),
    (re.compile(r"Target (page|closed)|Browser closed|Target crashed|Page crashed|"
                r"Session closed", re.I),
     SiteEvaluationStatus.BROWSER_ERROR),
]


def classify_exception(exc: BaseException) -> CrawlError:
    """Converte uma exceção arbitrária do Playwright/rede em CrawlError."""
    if isinstance(exc, CrawlError):
        return exc

    text = f"{type(exc).__name__}: {exc}"
    for pattern, status in _NET_PATTERNS:
        if pattern.search(text):
            return CrawlError(status, text, error_type=status.value)

    # TimeoutError do asyncio / Playwright sem mensagem casável
    if isinstance(exc, TimeoutError) or exc.__class__.__name__ == "TimeoutError":
        return CrawlError(SiteEvaluationStatus.TIMEOUT, text, error_type="timeout")

    return CrawlError(SiteEvaluationStatus.UNKNOWN_ERROR, text, error_type="unknown")


def status_for_http(http_status: int) -> SiteEvaluationStatus:
    """HTTP >= 400 na resposta principal."""
    return SiteEvaluationStatus.HTTP_ERROR if http_status >= 400 else SiteEvaluationStatus.SUCCESS
