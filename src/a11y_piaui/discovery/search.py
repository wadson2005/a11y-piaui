"""Provedores de busca para descoberta de URLs (fallback da heuristica).

Interface ``SearchProvider`` + implementacoes:

* ``DuckDuckGoProvider`` - HTML endpoint publico, sem chave. Best-effort:
  pode ser limitado/bloqueado; nesse caso retorna lista vazia e a descoberta
  segue apenas com a heuristica + fila de revisao manual.
* ``GoogleCseProvider`` - Custom Search JSON API (requer GOOGLE_CSE_KEY/CX).
* ``NullProvider``       - desliga a busca.

Blocklist de dominios nao-oficiais aplicada aqui e reforcada na pontuacao.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Protocol
from urllib.parse import parse_qs, urlparse

import httpx
from bs4 import BeautifulSoup

from a11y_piaui.config import SearchProviderName, Settings, get_settings
from a11y_piaui.logging_conf import get_logger

logger = get_logger(__name__)

BLOCKLIST_DOMAINS: frozenset[str] = frozenset({
    # redes sociais / enciclopedia / diretorios juridicos
    "facebook.com", "m.facebook.com", "instagram.com", "twitter.com", "x.com",
    "youtube.com", "youtu.be", "linkedin.com", "wikipedia.org", "wikiwand.com",
    "jusbrasil.com.br", "escavador.com", "cnm.org.br", "ibge.gov.br",
    "leismunicipais.com.br", "diariomunicipal.com.br", "diariooficial.com.br",
    "google.com", "bing.com", "duckduckgo.com",
    # agregadores / construtores de site de terceiros (decision.md secao 6:
    # "diretorios; agregadores; sites de terceiros"). Nao sao dominio
    # governamental; se forem o portal real do municipio, exigem confirmacao
    # humana explicita, nao selecao automatica.
    "sitesmunicipais.com.br", "cr2site.com",
})


@dataclass(slots=True)
class SearchHit:
    url: str
    title: str
    rank: int
    query: str


def registrable_domain(url: str) -> str:
    host = (urlparse(url).hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    parts = host.split(".")
    if len(parts) >= 3 and parts[-2] in {"gov", "com", "org", "leg"} and parts[-1] == "br":
        return ".".join(parts[-3:])
    return ".".join(parts[-2:]) if len(parts) >= 2 else host


def is_blocked(url: str) -> bool:
    host = (urlparse(url).hostname or "").lower()
    if not host:
        return True
    return any(host == d or host.endswith("." + d) for d in BLOCKLIST_DOMAINS)


def to_homepage(url: str) -> str:
    """Reduz uma URL de resultado de busca a raiz do dominio (esquema + host).

    O escopo do TCC e a homepage; buscadores frequentemente retornam paginas
    internas (``/transparencia``, ``/portalnoticias``...). Preserva o host
    (inclusive subdominio) e descarta path/query/fragment.
    """
    parsed = urlparse(url if re.match(r"^https?://", url) else f"https://{url}")
    if not parsed.hostname:
        return url
    scheme = parsed.scheme or "https"
    return f"{scheme}://{parsed.netloc}/"


class SearchProvider(Protocol):
    def search(self, query: str, *, limit: int = 5) -> list[SearchHit]: ...


class NullProvider:
    def search(self, query: str, *, limit: int = 5) -> list[SearchHit]:  # noqa: ARG002
        return []


class DuckDuckGoProvider:
    ENDPOINT = "https://html.duckduckgo.com/html/"

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()

    def search(self, query: str, *, limit: int = 5) -> list[SearchHit]:
        try:
            resp = httpx.post(
                self.ENDPOINT,
                data={"q": query, "kl": "br-pt"},
                headers={"User-Agent": self._settings.user_agent},
                timeout=self._settings.discovery_http_timeout_s,
                follow_redirects=True,
            )
            resp.raise_for_status()
        except Exception as exc:  # noqa: BLE001
            logger.warning("busca DuckDuckGo indisponivel para %r: %s", query, exc)
            return []

        soup = BeautifulSoup(resp.text, "lxml")
        hits: list[SearchHit] = []
        for rank, anchor in enumerate(soup.select("a.result__a"), start=1):
            href = anchor.get("href", "")
            target = _unwrap_ddg(href)
            if not target or is_blocked(target):
                continue
            hits.append(SearchHit(target, anchor.get_text(strip=True), rank, query))
            if len(hits) >= limit:
                break
        return hits


def _unwrap_ddg(href: str) -> str | None:
    if href.startswith("//"):
        href = "https:" + href
    parsed = urlparse(href)
    if "duckduckgo.com" in (parsed.hostname or "") and parsed.path.startswith("/l/"):
        uddg = parse_qs(parsed.query).get("uddg")
        return uddg[0] if uddg else None
    return href if href.startswith("http") else None


class GoogleCseProvider:
    ENDPOINT = "https://www.googleapis.com/customsearch/v1"

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()
        if not (self._settings.google_cse_key and self._settings.google_cse_cx):
            raise ValueError("GOOGLE_CSE_KEY e GOOGLE_CSE_CX sao obrigatorios para google_cse")

    def search(self, query: str, *, limit: int = 5) -> list[SearchHit]:
        try:
            resp = httpx.get(
                self.ENDPOINT,
                params={
                    "key": self._settings.google_cse_key,
                    "cx": self._settings.google_cse_cx,
                    "q": query,
                    "num": min(limit, 10),
                    "lr": "lang_pt",
                },
                timeout=self._settings.discovery_http_timeout_s,
            )
            resp.raise_for_status()
        except Exception as exc:  # noqa: BLE001
            logger.warning("Google CSE indisponivel para %r: %s", query, exc)
            return []

        hits: list[SearchHit] = []
        for rank, item in enumerate(resp.json().get("items", []), start=1):
            link = item.get("link", "")
            if not link or is_blocked(link):
                continue
            hits.append(SearchHit(link, item.get("title", ""), rank, query))
        return hits[:limit]


def get_search_provider(settings: Settings | None = None) -> SearchProvider:
    settings = settings or get_settings()
    provider = settings.discovery_search_provider
    if provider == SearchProviderName.NONE:
        return NullProvider()
    if provider == SearchProviderName.GOOGLE_CSE:
        try:
            return GoogleCseProvider(settings)
        except ValueError as exc:
            logger.warning("%s; usando NullProvider", exc)
            return NullProvider()
    return DuckDuckGoProvider(settings)


_PI_GOV = re.compile(r"\.pi\.gov\.br$", re.I)


def prefer_official(hits: list[SearchHit]) -> list[SearchHit]:
    """Ordena: .pi.gov.br > .gov.br > demais; empata pelo rank de busca."""

    def key(hit: SearchHit) -> tuple[int, int]:
        host = (urlparse(hit.url).hostname or "").lower()
        if _PI_GOV.search(host):
            tier = 0
        elif host.endswith(".gov.br"):
            tier = 1
        else:
            tier = 2
        return tier, hit.rank

    return sorted(hits, key=key)
