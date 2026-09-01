"""Pontuacao de confianca das URLs candidatas."""

from __future__ import annotations

from a11y_piaui.discovery.scoring import score_candidate
from a11y_piaui.discovery.validator import UrlValidation
from a11y_piaui.enums import CheckStatus, UrlSource


def _validation(**kw) -> UrlValidation:
    base = dict(
        url="https://teresina.pi.gov.br",
        status=CheckStatus.OK,
        reachable=True,
        http_status=200,
        final_url="https://teresina.pi.gov.br/",
        ssl_valid=True,
        looks_like_prefeitura=True,
        is_camara=False,
    )
    base.update(kw)
    return UrlValidation(**base)


def test_candidato_forte_pi_gov_br():
    scored = score_candidate(_validation(), "Teresina", source=UrlSource.HEURISTIC)
    assert scored.confidence >= 0.8
    assert "pi_gov_br" in scored.breakdown


def test_camara_penaliza():
    forte = score_candidate(_validation(), "Teresina", source=UrlSource.HEURISTIC).confidence
    camara = score_candidate(
        _validation(is_camara=True), "Teresina", source=UrlSource.HEURISTIC
    ).confidence
    assert camara < forte


def test_dominio_bloqueado_penaliza_forte():
    scored = score_candidate(
        _validation(
            url="https://facebook.com/prefeituradeteresina",
            final_url="https://facebook.com/prefeituradeteresina",
        ),
        "Teresina",
        source=UrlSource.SEARCH,
    )
    assert "blocked_domain" in scored.breakdown
    assert scored.confidence < 0.6


def test_inalcancavel_tem_confianca_baixa():
    scored = score_candidate(
        _validation(status=CheckStatus.DNS_ERROR, reachable=False, http_status=None,
                    looks_like_prefeitura=False),
        "Teresina",
        source=UrlSource.HEURISTIC,
    )
    assert scored.confidence < 0.6


def test_confianca_limitada_a_intervalo():
    scored = score_candidate(_validation(), "Teresina", source=UrlSource.HEURISTIC)
    assert 0.0 <= scored.confidence <= 1.0
