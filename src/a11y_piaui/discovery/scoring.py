"""Pontuação de confiança de uma URL candidata (0.0 - 1.0).

Pura e determinística: recebe a validação HTTP + contexto e devolve score +
detalhamento. O limiar de aceite vem de ``discovery_confidence_threshold``.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import urlparse

from a11y_piaui.discovery.candidates import domain_token, short_token
from a11y_piaui.discovery.search import is_blocked
from a11y_piaui.discovery.validator import UrlValidation
from a11y_piaui.enums import UrlSource

_WEIGHTS = {
    "reachable_2xx": 0.35,
    "pi_gov_br": 0.20,
    "other_gov_br": 0.10,
    "looks_like_prefeitura": 0.15,
    "name_in_host": 0.10,
    # Sem o nome do município no domínio, a URL pode ser de outro município ou de
    # um agregador: fica abaixo do limiar e vai para revisão manual.
    "name_not_in_host": -0.30,
    # Domínio .gov.br de OUTRA UF (ex.: cristalandia.to.gov.br) nunca é do Piauí.
    "other_uf_gov_br": -0.50,
    "ssl_valid": 0.10,
    "dns_ok_unreachable": -0.15,
    "is_camara": -0.25,
    "blocked_domain": -0.40,
    "not_a_site": -0.30,
}


# siglas das UFs exceto PI, para detectar domínios de prefeituras de outros estados
_OTHER_UFS = (
    "ac|al|ap|am|ba|ce|df|es|go|ma|mt|ms|mg|pa|pb|pr|pe|rj|rn|rs|ro|rr|sc|sp|se|to"
)
_OTHER_UF_RE = re.compile(rf"\.({_OTHER_UFS})\.gov\.br$")


@dataclass(slots=True)
class ScoredCandidate:
    url: str
    confidence: float
    breakdown: dict[str, float]
    reason: str


def score_candidate(
    validation: UrlValidation, municipality_name: str, *, source: UrlSource
) -> ScoredCandidate:
    host = (urlparse(validation.final_url or validation.url).hostname or "").lower()
    breakdown: dict[str, float] = {}

    if validation.status.value == "ok" and (validation.http_status or 0) < 400:
        breakdown["reachable_2xx"] = _WEIGHTS["reachable_2xx"]
    elif validation.status.value in {"http_error", "timeout", "connection_error", "redirect_error"}:
        breakdown["dns_ok_unreachable"] = _WEIGHTS["dns_ok_unreachable"]

    if host.endswith(".pi.gov.br"):
        breakdown["pi_gov_br"] = _WEIGHTS["pi_gov_br"]
    elif _OTHER_UF_RE.search(host):
        breakdown["other_uf_gov_br"] = _WEIGHTS["other_uf_gov_br"]
    elif host.endswith(".gov.br"):
        breakdown["other_gov_br"] = _WEIGHTS["other_gov_br"]

    if validation.looks_like_prefeitura:
        breakdown["looks_like_prefeitura"] = _WEIGHTS["looks_like_prefeitura"]

    tokens = {domain_token(municipality_name), short_token(municipality_name)}
    if any(tok and tok in host.replace(".", "") for tok in tokens):
        breakdown["name_in_host"] = _WEIGHTS["name_in_host"]
    elif host:
        breakdown["name_not_in_host"] = _WEIGHTS["name_not_in_host"]

    if validation.ssl_valid and validation.reachable:
        breakdown["ssl_valid"] = _WEIGHTS["ssl_valid"]

    if validation.is_camara:
        breakdown["is_camara"] = _WEIGHTS["is_camara"]
    if is_blocked(validation.final_url or validation.url):
        breakdown["blocked_domain"] = _WEIGHTS["blocked_domain"]
    if validation.status.value == "not_a_site":
        breakdown["not_a_site"] = _WEIGHTS["not_a_site"]

    raw = sum(breakdown.values())
    confidence = max(0.0, min(1.0, raw))
    reason = ", ".join(f"{k}{v:+.2f}" for k, v in breakdown.items()) or "sem sinais positivos"
    return ScoredCandidate(validation.url, round(confidence, 3), breakdown, reason)
