"""Ciclo de vida do navegador Playwright.

Um único processo de navegador e reutilizado para toda a execução; cada
município recebe um ``BrowserContext`` isolado (cookies/cache próprios), fechado
ao final. O navegador e reiniciado a cada ``browser_restart_every`` avaliações
para conter o crescimento de memória em execuções longas.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from a11y_piaui.config import Settings, get_settings
from a11y_piaui.crawler.errors import classify_exception
from a11y_piaui.logging_conf import get_logger

logger = get_logger(__name__)


class BrowserManager:
    """Gerencia Playwright + Browser e entrega páginas isoladas."""

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()
        self._playwright = None
        self._browser = None
        self._evals_since_restart = 0
        # Páginas em uso e condição para coordenar o reinício com avaliações
        # concorrentes: o navegador só é fechado quando nenhuma página esta aberta.
        self._active_pages = 0
        self._restarting = False
        self._cond = asyncio.Condition()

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

    @property
    def browser_version(self) -> str | None:
        """Versao do navegador em execução (ex.: '151.0.7922.34')."""
        return self._browser.version if self._browser is not None else None

    def _restart_due(self) -> bool:
        limit = self._settings.browser_restart_every
        return bool(limit) and self._evals_since_restart >= limit

    async def _acquire_slot(self) -> None:
        """Reserva uma página; se o reinício estiver pendente, executa-o com segurança.

        Garante que o navegador nunca é fechado com páginas de outras avaliações
        abertas (o que as faria falhar com ``browser_error``) e que apenas uma
        tarefa realiza o reinício.
        """
        async with self._cond:
            while True:
                if self._restarting:
                    await self._cond.wait()
                    continue
                if self._restart_due():
                    self._restarting = True
                    # drena: espera as páginas em andamento terminarem
                    await self._cond.wait_for(lambda: self._active_pages == 0)
                    try:
                        logger.info(
                            "reiniciando navegador apos %d avaliacoes", self._evals_since_restart
                        )
                        await self.close()
                        await self._start()
                        self._evals_since_restart = 0
                    finally:
                        self._restarting = False
                        self._cond.notify_all()
                    continue
                self._active_pages += 1
                return

    async def _release_slot(self) -> None:
        async with self._cond:
            self._active_pages -= 1
            self._evals_since_restart += 1
            self._cond.notify_all()

    @asynccontextmanager
    async def new_page(self, *, ignore_https_errors: bool = False) -> AsyncIterator:
        """Contexto+página isolados para uma avaliação. Fecha tudo ao sair.

        ``ignore_https_errors=True`` só é usado na reavaliação de sites com
        certificado inválido (ver ``ssl_fallback``).
        """
        await self._acquire_slot()
        try:
            if self._browser is None:
                raise RuntimeError("BrowserManager nao iniciado (use 'async with').")
            async with self._isolated_page(ignore_https_errors) as page:
                yield page
        finally:
            await self._release_slot()

    @asynccontextmanager
    async def _isolated_page(self, ignore_https_errors: bool = False) -> AsyncIterator:
        context = await self._browser.new_context(
            user_agent=self._settings.user_agent,
            viewport={
                "width": self._settings.viewport_width,
                "height": self._settings.viewport_height,
            },
            ignore_https_errors=ignore_https_errors,
            java_script_enabled=True,
            locale="pt-BR",
        )
        context.set_default_timeout(self._settings.page_load_timeout_ms)
        page = await context.new_page()
        try:
            yield page
        finally:
            try:
                await context.close()
            except Exception as exc:  # noqa: BLE001
                logger.warning("falha ao fechar contexto: %s", classify_exception(exc).message)
