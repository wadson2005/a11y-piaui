"""Ciclo de vida do navegador Playwright.

Um unico processo de navegador e reutilizado para toda a execucao; cada
municipio recebe um ``BrowserContext`` isolado (cookies/cache proprios), fechado
ao final. O navegador e reiniciado a cada ``browser_restart_every`` avaliacoes
para conter o crescimento de memoria em execucoes longas.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from a11y_piaui.config import Settings, get_settings
from a11y_piaui.crawler.errors import classify_exception
from a11y_piaui.logging_conf import get_logger

logger = get_logger(__name__)


class BrowserManager:
    """Gerencia Playwright + Browser e entrega paginas isoladas."""

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()
        self._playwright = None
        self._browser = None
        self._evals_since_restart = 0

    async def __aenter__(self) -> BrowserManager:
        await self._start()
        return self

    async def __aexit__(self, *_exc) -> None:
        await self.close()

    async def _start(self) -> None:
        from playwright.async_api import async_playwright

        self._playwright = await async_playwright().start()
        browser_type = getattr(self._playwright, self._settings.browser)
        self._browser = await browser_type.launch(
            headless=self._settings.headless,
            args=["--no-sandbox", "--disable-dev-shm-usage"],
        )
        logger.info(
            "navegador iniciado: %s headless=%s", self._settings.browser, self._settings.headless
        )

    async def close(self) -> None:
        try:
            if self._browser is not None:
                await self._browser.close()
        finally:
            self._browser = None
            if self._playwright is not None:
                await self._playwright.stop()
                self._playwright = None

    async def _maybe_restart(self) -> None:
        limit = self._settings.browser_restart_every
        if limit and self._evals_since_restart >= limit:
            logger.info("reiniciando navegador apos %d avaliacoes", self._evals_since_restart)
            await self.close()
            await self._start()
            self._evals_since_restart = 0

    @asynccontextmanager
    async def new_page(self) -> AsyncIterator:
        """Contexto+pagina isolados para uma avaliacao. Fecha tudo ao sair."""
        await self._maybe_restart()
        if self._browser is None:
            raise RuntimeError("BrowserManager nao iniciado (use 'async with').")

        context = await self._browser.new_context(
            user_agent=self._settings.user_agent,
            viewport={
                "width": self._settings.viewport_width,
                "height": self._settings.viewport_height,
            },
            ignore_https_errors=False,
            java_script_enabled=True,
            locale="pt-BR",
        )
        context.set_default_timeout(self._settings.page_load_timeout_ms)
        page = await context.new_page()
        try:
            yield page
        finally:
            self._evals_since_restart += 1
            try:
                await context.close()
            except Exception as exc:  # noqa: BLE001
                logger.warning("falha ao fechar contexto: %s", classify_exception(exc).message)
