"""Testes das correcoes pre-coleta: escopo WCAG do axe, reinicio seguro do
navegador, orcamento de timeout e URLs compartilhadas entre municipios."""

from __future__ import annotations

import asyncio

import pytest

from a11y_piaui.accessibility.axe_runner import AxeRunner
from a11y_piaui.config import Settings
from a11y_piaui.crawler.browser import BrowserManager
from a11y_piaui.enums import ConfirmationStatus


# --- escopo WCAG ----------------------------------------------------------
def test_axe_roda_somente_tags_wcag_21_a_aa(settings):
    opts = AxeRunner(settings=settings)._run_options()
    assert opts["runOnly"] == {
        "type": "tag",
        "values": ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"],
    }
    assert "best-practice" not in opts["runOnly"]["values"]


def test_axe_tags_configuraveis_por_env(monkeypatch):
    monkeypatch.setenv("AXE_RUN_TAGS", '["wcag2a","wcag21a"]')
    assert Settings().axe_run_tags == ("wcag2a", "wcag21a")


def test_axe_tags_vazias_rejeitadas(monkeypatch):
    monkeypatch.setenv("AXE_RUN_TAGS", "[]")
    with pytest.raises(ValueError):
        Settings()


# --- orcamento de timeout -------------------------------------------------
def test_timeout_total_insuficiente_para_retries_e_rejeitado(monkeypatch):
    monkeypatch.setenv("EVALUATION_TIMEOUT_MS", "90000")
    monkeypatch.setenv("PAGE_LOAD_TIMEOUT_MS", "30000")
    monkeypatch.setenv("NAV_RETRIES", "2")
    with pytest.raises(ValueError, match="EVALUATION_TIMEOUT_MS"):
        Settings()


def test_padroes_de_timeout_sao_consistentes():
    Settings()  # nao levanta


# --- reinicio seguro do navegador ----------------------------------------
class _FakeContext:
    def __init__(self, browser):
        self.browser = browser

    def set_default_timeout(self, _ms):
        pass

    async def new_page(self):
        return self

    async def close(self):
        pass


class _FakeBrowser:
    def __init__(self, log):
        self.closed = False
        self.log = log

    async def new_context(self, **_kw):
        assert not self.closed
        return _FakeContext(self)

    async def close(self):
        self.closed = True
        self.log.append("close")


async def test_reinicio_espera_paginas_abertas(settings, monkeypatch):
    monkeypatch.setenv("BROWSER_RESTART_EVERY", "3")
    from a11y_piaui import config as cfg

    cfg.get_settings.cache_clear()
    manager = BrowserManager(cfg.get_settings())
    log: list[str] = []

    async def fake_start():
        manager._browser = _FakeBrowser(log)
        log.append("start")

    async def fake_close():
        if manager._browser is not None:
            await manager._browser.close()
        manager._browser = None

    manager._start = fake_start  # type: ignore[method-assign]
    manager.close = fake_close  # type: ignore[method-assign]
    await manager._start()

    max_active = {"n": 0}
    sem = asyncio.Semaphore(4)  # como o EvaluationService (CRAWLER_CONCURRENCY)

    async def job(i):
        async with sem, manager.new_page() as page:
            max_active["n"] = max(max_active["n"], manager._active_pages)
            await asyncio.sleep(0.01 * (i % 3))
            # a pagina nunca pertence a um navegador ja fechado
            assert not page.browser.closed

    await asyncio.gather(*(job(i) for i in range(10)))
    assert log.count("close") >= 1  # reiniciou durante a execucao
    assert manager._active_pages == 0
    assert max_active["n"] >= 2  # houve concorrencia de fato


# --- URLs compartilhadas --------------------------------------------------
def test_url_compartilhada_volta_para_revisao(session, make_municipality):
    from a11y_piaui.discovery.service import _demote_shared_urls

    a = make_municipality("Campinas do Piauí", url="http://saojosedopeixe.pi.gov.br/")
    b = make_municipality("São José do Peixe", url="https://saojosedopeixe.pi.gov.br",
                          confirmed=True)
    c = make_municipality("Teresina", url="https://pmt.pi.gov.br")

    demoted = _demote_shared_urls(session)
    session.refresh(a.site)
    session.refresh(b.site)
    session.refresh(c.site)
    assert demoted == 1
    assert a.site.confirmation_status == ConfirmationStatus.NEEDS_MANUAL_REVIEW
    assert b.site.confirmation_status == ConfirmationStatus.MANUALLY_CONFIRMED
    assert c.site.confirmation_status == ConfirmationStatus.AUTO_SELECTED
