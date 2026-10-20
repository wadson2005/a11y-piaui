"""Navegacao ate a homepage do portal, com timeout, retry e classificacao.

Escopo do TCC: apenas a homepage de cada portal. Nao ha seguimento de links.
"""

from __future__ import annotations

import asyncio
import re
from dataclasses import dataclass

from a11y_piaui.config import Settings, get_settings
from a11y_piaui.crawler.errors import CrawlError, classify_exception
from a11y_piaui.enums import SiteEvaluationStatus
from a11y_piaui.logging_conf import get_logger

logger = get_logger(__name__)


# Titulos de telas de verificacao anti-bot (ex.: Cloudflare em pt-BR/en). Na
# execucao 6, 46 portais devolveram "Um momento, por favor..." e foram
# avaliados como se fossem a homepage.
_BOT_CHALLENGE_TITLE = re.compile(
    r"^\s*(um momento|just a moment|attention required|checking your browser|"
    r"verificando (seu|o) navegador|ddos-guard)",
    re.IGNORECASE,
)


def is_bot_challenge(title: str | None) -> bool:
    return bool(title) and _BOT_CHALLENGE_TITLE.search(title) is not None


@dataclass(slots=True)
class NavResult:
    final_url: str
    http_status: int | None
    title: str | None
    attempts: int


async def load_homepage(page, url: str, settings: Settings | None = None) -> NavResult:  # noqa: ANN001
    """Carrega ``url`` e retorna o estado da pagina.

    Faz ``nav_retries`` tentativas com backoff. A ultima excecao e convertida
    em ``CrawlError`` tipado e propagada.
    """
    settings = settings or get_settings()
    attempts = 0
    last_error: BaseException | None = None

    for attempt in range(1, settings.nav_retries + 2):
        attempts = attempt
        try:
            response = await page.goto(
                url,
                wait_until="domcontentloaded",
                timeout=settings.page_load_timeout_ms,
            )
            # Espera 'load' e um breve "settle" para sites dependentes de JS,
            # sem falhar se nao ocorrer dentro do prazo.
            try:
                await page.wait_for_load_state("load", timeout=settings.load_state_timeout_ms)
            except Exception:  # noqa: BLE001
                logger.debug("load nao concluiu no prazo para %s (seguindo)", url)
            if settings.settle_ms > 0:
                await page.wait_for_timeout(settings.settle_ms)

            final_url = page.url or url
            http_status = response.status if response is not None else None
            try:
                title = await page.title()
            except Exception:  # noqa: BLE001
                title = None

            if is_bot_challenge(title):
                # O axe avaliaria a tela de verificacao, nao o portal (ADR-020).
                raise CrawlError(
                    SiteEvaluationStatus.BLOCKED,
                    f"pagina de verificacao anti-bot em {final_url}: titulo {title!r}",
                    error_type="bot_challenge",
                    http_status=http_status,
                )
            if http_status is not None and http_status >= 400:
                logger.info("HTTP %s em %s (axe rodara mesmo assim)", http_status, final_url)
            return NavResult(final_url, http_status, title, attempts)

        except Exception as exc:  # noqa: BLE001
            last_error = exc
            crawl_error = classify_exception(exc)
            if attempt <= settings.nav_retries and crawl_error.status in _RETRYABLE:
                backoff = settings.retry_backoff_ms * attempt / 1000
                logger.warning(
                    "tentativa %d/%d falhou para %s (%s); retry em %.1fs",
                    attempt, settings.nav_retries + 1, url, crawl_error.error_type, backoff,
                )
                await asyncio.sleep(backoff)
                continue
            crawl_error.attempts = attempt
            raise crawl_error from exc

    final_error = classify_exception(last_error) if last_error else CrawlError(
        SiteEvaluationStatus.UNKNOWN_ERROR, "navegacao falhou sem excecao registrada"
    )
    final_error.attempts = attempts
    raise final_error


_RETRYABLE = {
    SiteEvaluationStatus.TIMEOUT,
    SiteEvaluationStatus.CONNECTION_ERROR,
    SiteEvaluationStatus.BROWSER_ERROR,
}
