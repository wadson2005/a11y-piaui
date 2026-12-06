"""Validação HTTP de uma URL candidata (sem navegador).

Trata domínio indisponível, timeout, erro DNS, certificado SSL inválido,
redirecionamentos e HTTP -> HTTPS. Extrai o <title> para heurística de
"parece portal de prefeitura".
"""

from __future__ import annotations

import re
import ssl
import time
from dataclasses import dataclass, field

import httpx

from a11y_piaui.config import Settings, get_settings
from a11y_piaui.enums import CheckStatus
from a11y_piaui.logging_conf import get_logger

logger = get_logger(__name__)

_TITLE_RE = re.compile(r"<title[^>]*>(.*?)</title>", re.I | re.S)
_PREFEITURA_RE = re.compile(r"prefeitura|munic[ií]pio|governo municipal", re.I)
_CAMARA_RE = re.compile(r"c[âa]mara municipal|poder legislativo", re.I)


@dataclass(slots=True)
class UrlValidation:
    url: str
    status: CheckStatus
    reachable: bool = False
    http_status: int | None = None
    final_url: str | None = None
    scheme_upgraded: bool = False
    ssl_valid: bool = True
    elapsed_ms: int | None = None
    page_title: str | None = None
    looks_like_prefeitura: bool = False
    is_camara: bool = False
    error: str | None = None
    notes: list[str] = field(default_factory=list)
    # HTML da resposta (usado na auditoria das URLs: nome do município, CNPJ).
    html: str | None = field(default=None, repr=False)


def _extract_title(html: str) -> str | None:
    match = _TITLE_RE.search(html or "")
    if not match:
        return None
    title = re.sub(r"\s+", " ", match.group(1)).strip()
    return title[:500] or None


def _classify_exception(exc: Exception) -> tuple[CheckStatus, str]:
    text = f"{type(exc).__name__}: {exc}"
    low = text.lower()
    if isinstance(exc, httpx.TooManyRedirects):
        return CheckStatus.REDIRECT_ERROR, text
    if isinstance(exc, (httpx.ConnectTimeout, httpx.ReadTimeout, httpx.PoolTimeout)):
        return CheckStatus.TIMEOUT, text
    if isinstance(exc, ssl.SSLError) or "ssl" in low or "certificate" in low:
        return CheckStatus.SSL_ERROR, text
    if isinstance(exc, httpx.ConnectError):
        if any(s in low for s in ("name or service not known", "getaddrinfo", "no address",
                                   "nodename nor servname", "name resolution")):
            return CheckStatus.DNS_ERROR, text
        return CheckStatus.CONNECTION_ERROR, text
    return CheckStatus.UNKNOWN, text


def _probe(
    url: str, settings: Settings, *, verify_ssl: bool, transport: httpx.BaseTransport | None = None
) -> UrlValidation:
    result = UrlValidation(url=url, status=CheckStatus.UNKNOWN)
    client_kwargs: dict = {
        "timeout": settings.discovery_http_timeout_s,
        "follow_redirects": True,
        "verify": verify_ssl,
        "headers": {"User-Agent": settings.user_agent},
    }
    if transport is not None:
        client_kwargs["transport"] = transport
    try:
        with httpx.Client(**client_kwargs) as client:
            t0 = time.perf_counter()
            resp = client.get(url)
            result.elapsed_ms = int((time.perf_counter() - t0) * 1000)

        result.http_status = resp.status_code
        result.final_url = str(resp.url)
        result.reachable = resp.status_code < 500
        result.scheme_upgraded = url.startswith("http://") and str(resp.url).startswith("https://")
        result.status = CheckStatus.HTTP_ERROR if resp.status_code >= 400 else CheckStatus.OK

        content_type = resp.headers.get("content-type", "").lower()
        if "html" in content_type or content_type == "":
            result.html = resp.text
            title = _extract_title(resp.text)
            result.page_title = title
            haystack = f"{title or ''} {resp.text[:4000]}"
            result.looks_like_prefeitura = bool(_PREFEITURA_RE.search(haystack))
            result.is_camara = bool(_CAMARA_RE.search(title or ""))
        else:
            result.status = CheckStatus.NOT_A_SITE
            result.notes.append(f"content-type inesperado: {content_type!r}")
    except Exception as exc:  # noqa: BLE001
        status, text = _classify_exception(exc)
        result.status = status
        result.error = text[:500]
        logger.debug("validacao falhou para %s: %s", url, text)
    return result


def validate_url(
    url: str,
    settings: Settings | None = None,
    *,
    transport: httpx.BaseTransport | None = None,
) -> UrlValidation:
    settings = settings or get_settings()
    if not re.match(r"^https?://", url):
        url = f"https://{url}"

    result = _probe(url, settings, verify_ssl=True, transport=transport)
    if result.status == CheckStatus.SSL_ERROR:
        insecure = _probe(url, settings, verify_ssl=False, transport=transport)
        if insecure.reachable:
            insecure.ssl_valid = False
            insecure.notes.append("acessivel apenas com verificacao de SSL desabilitada")
            return insecure
    return result
