"""Descoberta: sync IBGE, seleção de URL, revisão manual e seed."""

from __future__ import annotations

from a11y_piaui.discovery import service as disc
from a11y_piaui.discovery.ibge import IbgeMunicipality
from a11y_piaui.discovery.search import SearchHit
from a11y_piaui.discovery.validator import UrlValidation
from a11y_piaui.enums import (
    CandidateStatus,
    CheckStatus,
    CollectionStatus,
    ConfirmationStatus,
    UrlSource,
)


def _ibge(name: str, code: int) -> IbgeMunicipality:
    from a11y_piaui.discovery.ibge import slugify

    return IbgeMunicipality(code, name, slugify(name), "micro", "meso")


def test_sync_ibge_idempotente(session, monkeypatch):
    municipios = [_ibge("Teresina", 2211001), _ibge("Parnaiba", 2207702)]
    monkeypatch.setattr(disc, "fetch_piaui_municipalities", lambda *_a, **_k: municipios)

    first = disc.sync_ibge(session)
    second = disc.sync_ibge(session)
    session.commit()
    assert first.created == 2
    assert second.created == 0
    assert second.total == 2


def test_discover_urls_auto_seleciona_mas_nao_confirma(session, monkeypatch):
    """Score alto => AUTO_SELECTED (avaliável), NUNCA MANUALLY_CONFIRMED."""
    monkeypatch.setattr(
        disc, "fetch_piaui_municipalities", lambda *_a, **_k: [_ibge("Teresina", 2211001)]
    )
    disc.sync_ibge(session)
    session.commit()

    def fake_validate(url, settings, **_kw):
        if url.rstrip("/") == "https://teresina.pi.gov.br":
            return UrlValidation(
                url=url, status=CheckStatus.OK, reachable=True, http_status=200,
                final_url="https://teresina.pi.gov.br/", ssl_valid=True,
                looks_like_prefeitura=True, page_title="Prefeitura de Teresina",
            )
        return UrlValidation(url=url, status=CheckStatus.DNS_ERROR)

    monkeypatch.setattr(disc, "validate_url", fake_validate)

    result = disc.discover_urls(session, use_search=False, only_missing=True)
    session.commit()
    assert result.auto_selected == 1
    assert result.needs_review == 0

    site = disc.MunicipalityRepository(session).get_by_slug("teresina").site
    assert site.url == "https://teresina.pi.gov.br"
    assert site.url_source == UrlSource.HEURISTIC
    assert site.url_confidence is not None and site.url_confidence >= 0.6
    assert site.confirmation_status == ConfirmationStatus.AUTO_SELECTED
    assert site.confirmation_status != ConfirmationStatus.MANUALLY_CONFIRMED
    assert site.confirmed_at is None
    assert site.needs_manual_review is False
    assert site.collection_status == CollectionStatus.EVALUABLE

    candidate = next(
        c for c in site.municipality.url_candidates if c.url == "https://teresina.pi.gov.br"
    )
    assert candidate.status == CandidateStatus.SELECTED
    assert candidate.selected is True


def test_discover_urls_idempotente_nao_reprocessa_auto_selecionado(session, monkeypatch):
    monkeypatch.setattr(
        disc, "fetch_piaui_municipalities", lambda *_a, **_k: [_ibge("Teresina", 2211001)]
    )
    disc.sync_ibge(session)
    session.commit()
    monkeypatch.setattr(
        disc, "validate_url",
        lambda url, settings, **_kw: UrlValidation(
            url=url, status=CheckStatus.OK, reachable=True, http_status=200,
            final_url=url, ssl_valid=True, looks_like_prefeitura=True,
        ),
    )
    first = disc.discover_urls(session, use_search=False)
    session.commit()
    assert first.auto_selected == 1
    second = disc.discover_urls(session, use_search=False, only_missing=True)
    session.commit()
    assert second.processed == 0  # já auto-selecionado; não reprocessa


def test_discover_urls_persistencia_incremental_e_retomavel(session, monkeypatch):
    """commit_each=True: município já processado sobrevive a uma falha posterior;
    only_missing=True retoma apenas o que faltou."""
    monkeypatch.setattr(
        disc, "fetch_piaui_municipalities",
        lambda *_a, **_k: [_ibge("Aaa", 2200001), _ibge("Bbb", 2200002)],
    )
    disc.sync_ibge(session)
    session.commit()

    calls = {"n": 0}

    def flaky_validate(url, settings, **_kw):
        calls["n"] += 1
        # deixa o primeiro município concluir; falha ao validar o segundo
        if "bbb" in url:
            raise RuntimeError("falha de rede simulada")
        return UrlValidation(
            url=url, status=CheckStatus.OK, reachable=True, http_status=200,
            final_url=url, ssl_valid=True, looks_like_prefeitura=True,
        )

    monkeypatch.setattr(disc, "validate_url", flaky_validate)

    import pytest

    with pytest.raises(RuntimeError):
        disc.discover_urls(session, use_search=False, commit_each=True)
    session.rollback()

    repo = disc.MunicipalityRepository(session)
    assert repo.get_by_slug("aaa").site.confirmation_status == ConfirmationStatus.AUTO_SELECTED
    assert repo.get_by_slug("bbb").site.confirmation_status == ConfirmationStatus.NO_URL

    # retomada: valida tudo agora; deve processar SOMENTE bbb
    monkeypatch.setattr(
        disc, "validate_url",
        lambda url, settings, **_kw: UrlValidation(
            url=url, status=CheckStatus.OK, reachable=True, http_status=200,
            final_url=url, ssl_valid=True, looks_like_prefeitura=True,
        ),
    )
    result = disc.discover_urls(session, use_search=False, only_missing=True, commit_each=True)
    assert result.processed == 1
    assert repo.get_by_slug("bbb").site.confirmation_status == ConfirmationStatus.AUTO_SELECTED


def test_discover_urls_marca_revisao_quando_fraco(session, monkeypatch):
    monkeypatch.setattr(
        disc, "fetch_piaui_municipalities", lambda *_a, **_k: [_ibge("Lugar Incerto", 2299999)]
    )
    disc.sync_ibge(session)
    session.commit()

    monkeypatch.setattr(
        disc, "validate_url",
        lambda url, settings, **_kw: UrlValidation(url=url, status=CheckStatus.DNS_ERROR),
    )
    result = disc.discover_urls(session, use_search=False)
    session.commit()

    assert result.needs_review + result.unresolved == 1
    site = disc.MunicipalityRepository(session).get_by_slug("lugar-incerto").site
    assert site.needs_manual_review is True
    assert site.confirmation_status == ConfirmationStatus.NEEDS_MANUAL_REVIEW
    assert site.collection_status in (
        CollectionStatus.URL_UNCONFIRMED, CollectionStatus.PENDING
    )


def test_discover_urls_usa_busca_como_fallback(session, monkeypatch):
    monkeypatch.setattr(
        disc, "fetch_piaui_municipalities", lambda *_a, **_k: [_ibge("Teresina", 2211001)]
    )
    disc.sync_ibge(session)
    session.commit()

    class FakeProvider:
        def search(self, query, *, limit=5):
            # deep-link: deve ser normalizado para a raiz (escopo = homepage)
            return [SearchHit("https://portal.teresina.pi.gov.br/noticias/2026", "P", 1, query)]

    def fake_validate(url, settings, **_kw):
        # só a raiz (sem path) e alcançável; heurísticas não resolvem
        reachable = url.rstrip("/") == "https://portal.teresina.pi.gov.br"
        return UrlValidation(
            url=url,
            status=CheckStatus.OK if reachable else CheckStatus.CONNECTION_ERROR,
            reachable=reachable,
            http_status=200 if reachable else None,
            final_url=url if reachable else None,
            ssl_valid=True,
            looks_like_prefeitura=reachable,
            page_title="Prefeitura de Teresina" if reachable else None,
        )

    monkeypatch.setattr(disc, "validate_url", fake_validate)
    result = disc.discover_urls(session, use_search=True, provider=FakeProvider())
    session.commit()

    assert result.auto_selected == 1
    site = disc.MunicipalityRepository(session).get_by_slug("teresina").site
    assert site.url == "https://portal.teresina.pi.gov.br/"  # sem o /noticias/2026
    assert site.url_source == UrlSource.SEARCH
    assert site.confirmation_status == ConfirmationStatus.AUTO_SELECTED


def test_set_manual_url_e_import_seed(session, monkeypatch, tmp_path):
    monkeypatch.setattr(
        disc, "fetch_piaui_municipalities",
        lambda *_a, **_k: [_ibge("Teresina", 2211001), _ibge("Picos", 2208007)],
    )
    disc.sync_ibge(session)
    session.commit()

    disc.set_manual_url(session, "teresina", "pmt.pi.gov.br", note="conferido no portal gov.br")
    session.commit()
    site = disc.MunicipalityRepository(session).get_by_slug("teresina").site
    assert site.url == "https://pmt.pi.gov.br"
    assert site.url_source == UrlSource.MANUAL
    assert site.confirmation_status == ConfirmationStatus.MANUALLY_CONFIRMED
    assert site.confirmed_at is not None
    assert "gov.br" in site.confirmation_source
    cand = next(c for c in site.municipality.url_candidates if c.url == "https://pmt.pi.gov.br")
    assert cand.status == CandidateStatus.MANUALLY_CONFIRMED

    csv_path = tmp_path / "seed.csv"
    csv_path.write_text(
        "slug,url,source\npicos,https://picos.pi.gov.br,contato prefeitura\n", encoding="utf-8"
    )
    applied = disc.import_seed(session, csv_path)
    session.commit()
    assert applied == 1
    picos_site = disc.MunicipalityRepository(session).get_by_slug("picos").site
    assert picos_site.url == "https://picos.pi.gov.br"
    assert picos_site.confirmation_status == ConfirmationStatus.MANUALLY_CONFIRMED


def test_reprocesso_com_blocklist_derruba_selecao_anterior(session, monkeypatch):
    """URL de terceiro selecionada antes -> após entrar na blocklist e reprocessar,
    o município cai para needs_manual_review e a candidata orfa e desmarcada."""
    from a11y_piaui.discovery import search as search_mod

    monkeypatch.setattr(
        disc, "fetch_piaui_municipalities", lambda *_a, **_k: [_ibge("Aroazes", 2200706)]
    )
    disc.sync_ibge(session)
    session.commit()

    # domínio de terceiro SEM path (to_homepage o preserva)
    third_party = "https://aroazes-pi.cr2site.com/"

    class FakeProvider:
        def search(self, query, *, limit=5):
            if search_mod.is_blocked(third_party):
                return []
            return [SearchHit(third_party, "Prefeitura de Aroazes", 1, query)]

    def fake_validate(url, settings, **_kw):
        reachable = url.rstrip("/") == third_party.rstrip("/")
        return UrlValidation(
            url=url,
            status=CheckStatus.OK if reachable else CheckStatus.DNS_ERROR,
            reachable=reachable,
            http_status=200 if reachable else None,
            final_url=url if reachable else None,
            ssl_valid=True,
            looks_like_prefeitura=reachable,
            page_title="Prefeitura de Aroazes" if reachable else None,
        )

    monkeypatch.setattr(disc, "validate_url", fake_validate)
    provider = FakeProvider()

    # 1a passada: domínio ainda NÃO esta na blocklist -> e selecionado
    monkeypatch.setattr(search_mod, "BLOCKLIST_DOMAINS", frozenset())
    monkeypatch.setattr(disc, "is_blocked", lambda u: False)
    disc.discover_urls(session, use_search=True, provider=provider, commit_each=True)
    site = disc.MunicipalityRepository(session).get_by_slug("aroazes").site
    assert site.url == third_party
    assert site.confirmation_status == ConfirmationStatus.AUTO_SELECTED

    # 2a passada: domínio na blocklist, reprocessando (only_missing=False)
    monkeypatch.setattr(search_mod, "BLOCKLIST_DOMAINS", frozenset({"cr2site.com"}))
    monkeypatch.setattr(disc, "is_blocked", search_mod.is_blocked)
    disc.discover_urls(
        session, use_search=True, provider=provider, only_missing=False, commit_each=True
    )
    session.refresh(site)
    assert site.confirmation_status == ConfirmationStatus.NEEDS_MANUAL_REVIEW
    cand = next(
        c for c in site.municipality.url_candidates if c.url == third_party
    )
    assert cand.selected is False
    assert cand.status != CandidateStatus.SELECTED


def test_reject_url_registra_e_limpa_catalogo(session, monkeypatch):
    monkeypatch.setattr(
        disc, "fetch_piaui_municipalities", lambda *_a, **_k: [_ibge("Teresina", 2211001)]
    )
    disc.sync_ibge(session)
    monkeypatch.setattr(
        disc, "validate_url",
        lambda url, settings, **_kw: UrlValidation(
            url=url, status=CheckStatus.OK, reachable=True, http_status=200,
            final_url=url, ssl_valid=True, looks_like_prefeitura=True,
        ),
    )
    disc.discover_urls(session, use_search=False)
    session.commit()
    site = disc.MunicipalityRepository(session).get_by_slug("teresina").site
    chosen = site.url

    disc.reject_url(session, "teresina", chosen, note="dominio de terceiros")
    session.commit()
    session.refresh(site)
    assert site.url is None
    assert site.confirmation_status == ConfirmationStatus.NEEDS_MANUAL_REVIEW
    cand = next(c for c in site.municipality.url_candidates if c.url == chosen)
    assert cand.status == CandidateStatus.REJECTED
    assert cand.confirmed_at is not None


def test_confirm_auto_selected_respeita_limiar_de_score(session, monkeypatch):
    """Score alto -> confirmado em lote; score abaixo do limiar permanece intocado."""
    monkeypatch.setattr(
        disc, "fetch_piaui_municipalities",
        lambda *_a, **_k: [_ibge("Teresina", 2211001), _ibge("Lugar Incerto", 2299999)],
    )
    disc.sync_ibge(session)
    session.commit()

    def fake_validate(url, settings, **_kw):
        return UrlValidation(
            url=url, status=CheckStatus.OK, reachable=True, http_status=200,
            final_url=url, ssl_valid=True, looks_like_prefeitura=True,
        )

    monkeypatch.setattr(disc, "validate_url", fake_validate)
    disc.discover_urls(session, use_search=False)
    session.commit()

    repo = disc.MunicipalityRepository(session)
    teresina = repo.get_by_slug("teresina").site
    incerto = repo.get_by_slug("lugar-incerto").site
    assert teresina.url_confidence is not None and incerto.url_confidence is not None
    # força um score abaixo do limiar que será usado no teste, sem mexer no de teresina
    incerto.url_confidence = min(incerto.url_confidence, teresina.url_confidence - 0.01)
    session.commit()

    threshold = teresina.url_confidence
    confirmed = disc.confirm_auto_selected(session, min_score=threshold, source="teste em lote")
    session.commit()

    assert confirmed == ["teresina"]
    session.refresh(teresina)
    session.refresh(incerto)
    assert teresina.confirmation_status == ConfirmationStatus.MANUALLY_CONFIRMED
    assert teresina.confirmation_source == "teste em lote"
    assert teresina.confirmed_at is not None
    assert incerto.confirmation_status == ConfirmationStatus.AUTO_SELECTED


def test_confirm_auto_selected_ignora_quem_ja_esta_abaixo_do_limiar(session, monkeypatch):
    monkeypatch.setattr(
        disc, "fetch_piaui_municipalities", lambda *_a, **_k: [_ibge("Teresina", 2211001)]
    )
    disc.sync_ibge(session)
    session.commit()
    monkeypatch.setattr(
        disc, "validate_url",
        lambda url, settings, **_kw: UrlValidation(
            url=url, status=CheckStatus.OK, reachable=True, http_status=200,
            final_url=url, ssl_valid=True, looks_like_prefeitura=True,
        ),
    )
    disc.discover_urls(session, use_search=False)
    session.commit()

    confirmed = disc.confirm_auto_selected(session, min_score=0.99)
    session.commit()
    assert confirmed == []
    site = disc.MunicipalityRepository(session).get_by_slug("teresina").site
    assert site.confirmation_status == ConfirmationStatus.AUTO_SELECTED


def test_list_for_review(session, monkeypatch):
    monkeypatch.setattr(
        disc, "fetch_piaui_municipalities",
        lambda *_a, **_k: [_ibge("Teresina", 2211001), _ibge("Picos", 2208007)],
    )
    disc.sync_ibge(session)
    disc.set_manual_url(session, "teresina", "https://pmt.pi.gov.br")
    session.commit()

    rows = disc.list_for_review(session)
    slugs = {r["slug"] for r in rows}
    assert "picos" in slugs
    assert "teresina" not in slugs
