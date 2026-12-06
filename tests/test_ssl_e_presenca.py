"""Certificado SSL inválido (reavaliação) e classificação de presença digital."""

from __future__ import annotations

from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta

import pytest

from a11y_piaui.crawler.errors import CrawlError
from a11y_piaui.db.models import EvaluationRun, SiteEvaluation
from a11y_piaui.dto import EvaluationTarget
from a11y_piaui.enums import (
    ConfirmationStatus,
    EvaluationRunStatus,
    PresenceCategory,
    RunTrigger,
    SiteEvaluationStatus,
)
from a11y_piaui.evaluation import site_evaluator as se
from a11y_piaui.metrics.presence import presence_report

S = SiteEvaluationStatus


# --- SSL ------------------------------------------------------------------
class _FakeBrowser:
    def __init__(self):
        self.calls: list[bool] = []

    @asynccontextmanager
    async def new_page(self, *, ignore_https_errors=False):
        self.calls.append(ignore_https_errors)
        yield {"ignore": ignore_https_errors}


class _FakeAxe:
    async def run(self, page):
        return {"testEngine": {"version": "4.10.2"}, "violations": [], "incomplete": []}


def _target():
    return EvaluationTarget(1, 2200001, "Teste", "teste", "https://teste.pi.gov.br")


@pytest.fixture
def fake_nav(monkeypatch):
    from a11y_piaui.crawler.page_loader import NavResult

    async def load_ok(page, url, settings=None):
        if not page["ignore"]:
            raise CrawlError(S.SSL_ERROR, "net::ERR_CERT_DATE_INVALID")
        return NavResult(url, 200, "Prefeitura", 1)

    monkeypatch.setattr(se, "load_homepage", load_ok)


async def test_ssl_invalido_e_reavaliado_e_marcado(settings, fake_nav):
    browser = _FakeBrowser()
    ev = se.PlaywrightSiteEvaluator(browser, axe_runner=_FakeAxe(), settings=settings)
    out = await ev.evaluate(_target())
    assert browser.calls == [False, True]
    assert out.status is S.SUCCESS
    assert out.ssl_invalid is True
    assert "certificado SSL invalido" in out.error_message
    assert out.normalized is not None


async def test_ssl_fallback_desligado_mantem_erro(monkeypatch, fake_nav):
    monkeypatch.setenv("SSL_FALLBACK", "false")
    from a11y_piaui import config as cfg

    cfg.get_settings.cache_clear()
    browser = _FakeBrowser()
    ev = se.PlaywrightSiteEvaluator(browser, axe_runner=_FakeAxe(), settings=cfg.get_settings())
    out = await ev.evaluate(_target())
    assert browser.calls == [False]
    assert out.status is S.SSL_ERROR
    assert out.ssl_invalid is False


# --- presença digital -----------------------------------------------------
def _run(session, parent=None):
    run = EvaluationRun(
        trigger=RunTrigger.RETRY_FAILED if parent else RunTrigger.FULL,
        status=EvaluationRunStatus.COMPLETED,
        parent_run_id=parent,
        config_snapshot={},
        tool_versions={},
    )
    session.add(run)
    session.flush()
    return run.id


def _ev(session, run_id, mun, status, *, when, http=None, conf=ConfirmationStatus.AUTO_SELECTED,
        ssl=False):
    session.add(
        SiteEvaluation(
            run_id=run_id, municipality_id=mun.id, status=status, http_status=http,
            requested_url=mun.site.url, site_confirmation_status=conf, started_at=when,
            ssl_invalid=ssl,
        )
    )


def test_classificacao_das_quatro_categorias(session, make_municipality):
    d1 = datetime(2026, 10, 1, 10, tzinfo=UTC)
    d2 = d1 + timedelta(days=1)

    ok = make_municipality("Avaliado", url="https://avaliado.pi.gov.br")
    ssl = make_municipality("ComSSL", url="https://comssl.pi.gov.br")
    sem = make_municipality("SemSite")  # sem URL
    fora2 = make_municipality("ForaDoAr", url="https://foradoar.pi.gov.br")
    fora1 = make_municipality("CaiuUmaVez", url="https://caiuumavez.pi.gov.br")
    mesmo_dia = make_municipality("MesmoDia", url="https://mesmodia.pi.gov.br")
    volta = make_municipality("Voltou", url="https://voltou.pi.gov.br")
    bloq = make_municipality("Bloqueado", url="https://bloqueado.pi.gov.br")
    duvida = make_municipality("Duvidosa", url="https://duvidosa.com")
    tool = make_municipality("ErroTool", url="https://errotool.pi.gov.br")

    r1 = _run(session)
    r2 = _run(session, parent=r1)
    _ev(session, r1, ok, S.SUCCESS, when=d1)
    _ev(session, r1, ssl, S.SUCCESS, when=d1, ssl=True)
    _ev(session, r1, sem, S.SKIPPED_NO_URL, when=d1)
    _ev(session, r1, fora2, S.DNS_ERROR, when=d1)
    _ev(session, r2, fora2, S.TIMEOUT, when=d2)
    _ev(session, r1, fora1, S.CONNECTION_ERROR, when=d1)
    _ev(session, r1, mesmo_dia, S.DNS_ERROR, when=d1)
    _ev(session, r2, mesmo_dia, S.DNS_ERROR, when=d1 + timedelta(hours=2))
    _ev(session, r1, volta, S.TIMEOUT, when=d1)
    _ev(session, r2, volta, S.SUCCESS, when=d2)
    _ev(session, r1, bloq, S.HTTP_ERROR, when=d1, http=403)
    _ev(session, r1, duvida, S.SUCCESS, when=d1, conf=ConfirmationStatus.NEEDS_MANUAL_REVIEW)
    _ev(session, r1, tool, S.AXE_FAILED, when=d1)
    session.commit()

    rep = presence_report(session, r1)
    cat = {r["municipio"]: r["categoria"] for r in rep.rows}
    P = PresenceCategory
    assert cat["Avaliado"] == P.AVALIADO.value
    assert cat["ComSSL"] == P.AVALIADO.value
    assert cat["SemSite"] == P.SEM_SITE.value
    assert cat["ForaDoAr"] == P.INDISPONIVEL.value
    assert cat["CaiuUmaVez"] == P.AGUARDA_2A_TENTATIVA.value
    assert cat["MesmoDia"] == P.AGUARDA_2A_TENTATIVA.value  # 2 falhas, mas no mesmo dia
    assert cat["Voltou"] == P.AVALIADO.value  # repescagem com sucesso prevalece
    assert cat["Bloqueado"] == P.BLOQUEIO.value
    assert cat["Duvidosa"] == P.URL_PENDENTE_REVISAO.value
    assert cat["ErroTool"] == P.ERRO_FERRAMENTA.value
    assert rep.run_ids == [r1, r2]
    assert rep.ssl_invalid_count == 1
    assert rep.pending == 4
    assert sum(rep.counts.values()) == len(rep.rows) == 10


def test_municipio_sem_avaliacao_e_sem_url_conta_como_sem_site(session, make_municipality):
    make_municipality("NuncaAvaliado")
    r1 = _run(session)
    session.commit()
    rep = presence_report(session, r1)
    assert rep.rows[0]["categoria"] == PresenceCategory.SEM_SITE.value
