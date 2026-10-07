"""Avaliacao de acessibilidade de UM municipio (homepage + axe-core).

``SiteEvaluator`` e um Protocol para permitir substituir a implementacao real
(Playwright) por um fake nos testes, sem depender de rede/navegador.
"""

from __future__ import annotations

import asyncio
import time
from datetime import UTC, datetime
from typing import Protocol

from a11y_piaui.accessibility.axe_runner import AxeRunner
from a11y_piaui.accessibility.normalizer import normalize_axe_payload
from a11y_piaui.config import Settings, get_settings
from a11y_piaui.crawler.browser import BrowserManager
from a11y_piaui.crawler.errors import CrawlError, classify_exception
from a11y_piaui.crawler.page_loader import load_homepage
from a11y_piaui.dto import EvaluationOutcome, EvaluationTarget
from a11y_piaui.enums import SiteEvaluationStatus
from a11y_piaui.logging_conf import get_logger

logger = get_logger(__name__)


class SiteEvaluator(Protocol):
    async def evaluate(self, target: EvaluationTarget) -> EvaluationOutcome: ...


class PlaywrightSiteEvaluator:
    """Implementacao real: navega ate a homepage e roda o axe-core sobre o DOM."""

    def __init__(
        self,
        browser: BrowserManager,
        axe_runner: AxeRunner | None = None,
        settings: Settings | None = None,
    ) -> None:
        self._browser = browser
        self._settings = settings or get_settings()
        self._axe = axe_runner or AxeRunner(settings=self._settings)

    async def evaluate(self, target: EvaluationTarget) -> EvaluationOutcome:
        started = datetime.now(UTC)
        t0 = time.perf_counter()
        viewport = f"{self._settings.viewport_width}x{self._settings.viewport_height}"

        if not target.url:
            return EvaluationOutcome(
                target=target,
                status=SiteEvaluationStatus.SKIPPED_NO_URL,
                started_at=started,
                finished_at=datetime.now(UTC),
                duration_ms=0,
                error_type="skipped_no_url",
                error_message="municipio sem URL confirmada no catalogo",
            )

        timeout_s = self._settings.evaluation_timeout_ms / 1000
        try:
            outcome = await asyncio.wait_for(
                self._evaluate_inner(target, started, viewport), timeout=timeout_s
            )
        except TimeoutError:
            outcome = self._failure(
                target, started, t0, viewport,
                SiteEvaluationStatus.TIMEOUT,
                error_type="timeout",
                message=f"avaliacao excedeu {timeout_s:.0f}s",
            )
        except Exception as exc:  # noqa: BLE001 - isolamento total por municipio
            crawl_error = classify_exception(exc)
            outcome = self._failure(
                target, started, t0, viewport,
                crawl_error.status,
                error_type=crawl_error.error_type,
                message=crawl_error.message,
                http_status=crawl_error.http_status,
                attempts=getattr(crawl_error, "attempts", 1),
            )

        outcome.duration_ms = int((time.perf_counter() - t0) * 1000)
        outcome.finished_at = datetime.now(UTC)
        return outcome

    async def _evaluate_inner(
        self, target: EvaluationTarget, started: datetime, viewport: str
    ) -> EvaluationOutcome:
        try:
            return await self._evaluate_once(target, started, viewport)
        except CrawlError as exc:
            if exc.status is not SiteEvaluationStatus.SSL_ERROR or not self._settings.ssl_fallback:
                raise
            ssl_message = exc.message
        # Certificado invalido: o cidadao ve um alerta de seguranca antes do portal.
        # Registra-se a condicao e avalia-se o conteudo ignorando o erro de certificado.
        logger.info("%s: certificado SSL invalido; reavaliando ignorando o erro", target.slug)
        outcome = await self._evaluate_once(
            target, started, viewport, ignore_https_errors=True
        )
        outcome.ssl_invalid = True
        note = f"certificado SSL invalido (avaliado ignorando o erro): {ssl_message}"
        outcome.error_message = (
            f"{outcome.error_message} | {note}" if outcome.error_message else note
        )[:4000]
        outcome.attempts += 1
        return outcome

    async def _evaluate_once(
        self,
        target: EvaluationTarget,
        started: datetime,
        viewport: str,
        *,
        ignore_https_errors: bool = False,
    ) -> EvaluationOutcome:
        assert target.url is not None
        async with self._browser.new_page(ignore_https_errors=ignore_https_errors) as page:
            nav = await load_homepage(page, target.url, self._settings)
            try:
                payload = await self._axe.run(page)
            except RuntimeError as exc:
                return EvaluationOutcome(
                    target=target,
                    status=SiteEvaluationStatus.AXE_FAILED,
                    requested_url=target.url,
                    final_url=nav.final_url,
                    http_status=nav.http_status,
                    started_at=started,
                    attempts=nav.attempts,
                    page_title=nav.title,
                    user_agent=self._settings.user_agent,
                    viewport=viewport,
                    error_type="axe_failed",
                    error_message=str(exc),
                )

        normalized = normalize_axe_payload(
            payload,
            html_max_chars=self._settings.node_html_max_chars,
            normalize_pass_nodes=self._settings.normalize_pass_nodes,
        )
        status = SiteEvaluationStatus.SUCCESS
        error_type = error_message = None
        if nav.http_status is not None and nav.http_status >= 400:
            status = SiteEvaluationStatus.HTTP_ERROR
            error_type = "http_error"
            error_message = f"HTTP {nav.http_status} (dados do axe preservados)"

        engine = payload.get("testEngine") or {}
        return EvaluationOutcome(
            target=target,
            status=status,
            requested_url=target.url,
            final_url=nav.final_url,
            http_status=nav.http_status,
            started_at=started,
            attempts=nav.attempts,
            error_type=error_type,
            error_message=error_message,
            page_title=nav.title,
            axe_version=engine.get("version"),
            user_agent=self._settings.user_agent,
            viewport=viewport,
            raw_payload=payload,
            normalized=normalized,
        )

    @staticmethod
    def _failure(
        target: EvaluationTarget,
        started: datetime,
        t0: float,
        viewport: str,
        status: SiteEvaluationStatus,
        *,
        error_type: str,
        message: str,
        http_status: int | None = None,
        attempts: int = 1,
    ) -> EvaluationOutcome:
        return EvaluationOutcome(
            target=target,
            status=status,
            requested_url=target.url,
            http_status=http_status,
            started_at=started,
            duration_ms=int((time.perf_counter() - t0) * 1000),
            error_type=error_type,
            error_message=message[:4000],
            viewport=viewport,
            attempts=attempts,
        )
