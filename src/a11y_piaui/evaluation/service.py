"""Orquestração de uma execução (run) de avaliação.

Garantias:

* Concorrência limitada por ``crawler_concurrency`` (carga responsável).
* Isolamento total: a falha de um município nunca interrompe os demais.
* Persistência incremental: cada município e gravado em transação própria,
  logo a execução pode ser retomada (``resume``) após interrupção.
* Reexecutar => nova ``EvaluationRun`` (histórico preservado).
"""

from __future__ import annotations

import asyncio
import hashlib
import platform
from dataclasses import dataclass
from importlib.metadata import PackageNotFoundError, version

from a11y_piaui import __version__
from a11y_piaui.accessibility.axe_runner import AxeSource
from a11y_piaui.config import Settings, get_settings
from a11y_piaui.crawler.browser import BrowserManager
from a11y_piaui.crawler.errors import classify_exception
from a11y_piaui.crawler.host_throttle import HostThrottle
from a11y_piaui.db.base import session_scope
from a11y_piaui.dto import EvaluationOutcome, EvaluationTarget
from a11y_piaui.enums import EvaluationRunStatus, RunTrigger, SiteEvaluationStatus
from a11y_piaui.evaluation.site_evaluator import PlaywrightSiteEvaluator, SiteEvaluator
from a11y_piaui.logging_conf import get_logger
from a11y_piaui.persistence.repositories import EvaluationRepository, MunicipalityRepository

logger = get_logger(__name__)


@dataclass(slots=True)
class RunReport:
    run_id: int
    status: EvaluationRunStatus
    total: int
    success: int
    failed: int
    skipped: int


def _tool_versions(browser_version: str | None = None) -> dict:
    versions = {
        "a11y_piaui": __version__,
        "python": platform.python_version(),
        "axe_core": get_settings().axe_core_version,
    }
    axe_path = get_settings().axe_js_path
    if axe_path.is_file():
        versions["axe_core_sha256"] = hashlib.sha256(axe_path.read_bytes()).hexdigest()
    if browser_version:
        versions["browser"] = browser_version
    # O pacote playwright não expõe __version__; a versão vem dos metadados
    # da distribuição instalada.
    try:
        versions["playwright"] = version("playwright")
    except PackageNotFoundError:
        logger.warning("pacote playwright nao encontrado; versao nao registrada")
        versions["playwright"] = "unavailable"
    return versions


class EvaluationService:
    """Coordena descoberta de alvos, execução concorrente e persistência."""

    def __init__(
        self,
        evaluator: SiteEvaluator | None = None,
        settings: Settings | None = None,
        database_url: str | None = None,
    ) -> None:
        self._settings = settings or get_settings()
        self._database_url = database_url
        self._evaluator = evaluator  # se None, usa Playwright (criado em run)
        self._own_browser: BrowserManager | None = None

    # ------------------------------------------------------------------
    async def run_full(
        self, *, only_slugs: list[str] | None = None, limit: int | None = None,
        label: str | None = None, only_confirmed: bool = False,
    ) -> RunReport:
        with session_scope(self._database_url) as session:
            targets = MunicipalityRepository(session).targets_for_evaluation(
                only_slugs=only_slugs, only_confirmed=only_confirmed
            )
        if limit is not None:
            targets = targets[:limit]
        trigger = RunTrigger.SINGLE if only_slugs else RunTrigger.FULL
        return await self._execute(targets, trigger=trigger, label=label)

    async def resume(self, run_id: int) -> RunReport:
        with session_scope(self._database_url) as session:
            repo = EvaluationRepository(session, self._settings)
            run = repo.get_run(run_id)
            if run is None:
                raise ValueError(f"execucao {run_id} nao encontrada")
            done = repo.evaluated_municipality_ids(run_id)
            all_targets = MunicipalityRepository(session).targets_for_evaluation()
        pending = [t for t in all_targets if t.municipality_id not in done]
        logger.info("retomando execucao %d: %d pendentes", run_id, len(pending))
        return await self._execute(pending, trigger=RunTrigger.RESUME, existing_run_id=run_id)

    async def retry_failed(self, run_id: int, *, label: str | None = None) -> RunReport:
        with session_scope(self._database_url) as session:
            repo = EvaluationRepository(session, self._settings)
            if repo.get_run(run_id) is None:
                raise ValueError(f"execucao {run_id} nao encontrada")
            failed_ids = set(repo.failed_targets_from_run(run_id))
            all_targets = MunicipalityRepository(session).targets_for_evaluation()
        targets = [t for t in all_targets if t.municipality_id in failed_ids]
        logger.info("reavaliando %d municipios que falharam na execucao %d", len(targets), run_id)
        return await self._execute(
            targets, trigger=RunTrigger.RETRY_FAILED, parent_run_id=run_id, label=label
        )

    # ------------------------------------------------------------------
    async def _execute(
        self,
        targets: list[EvaluationTarget],
        *,
        trigger: RunTrigger,
        label: str | None = None,
        parent_run_id: int | None = None,
        existing_run_id: int | None = None,
    ) -> RunReport:
        evaluator, teardown = await self._ensure_evaluator()
        try:
            with session_scope(self._database_url) as session:
                repo = EvaluationRepository(session, self._settings)
                if existing_run_id is not None:
                    run = repo.get_run(existing_run_id)
                    run.status = EvaluationRunStatus.RUNNING
                else:
                    run = repo.create_run(
                        trigger=trigger,
                        total_targets=len(targets),
                        label=label,
                        parent_run_id=parent_run_id,
                        tool_versions=_tool_versions(
                            self._own_browser.browser_version if self._own_browser else None
                        ),
                    )
                run_id = run.id

            final_status = await self._run_loop(run_id, targets, evaluator)

            with session_scope(self._database_url) as session:
                repo = EvaluationRepository(session, self._settings)
                run = repo.get_run(run_id)
                repo.finish_run(run, final_status)
                report = RunReport(
                    run_id=run_id,
                    status=final_status,
                    total=run.total_targets,
                    success=run.completed_count,
                    failed=run.failed_count,
                    skipped=run.skipped_count,
                )
            logger.info(
                "execucao %d encerrada: status=%s ok=%d falhas=%d pulados=%d",
                report.run_id, report.status.value, report.success, report.failed, report.skipped,
            )
            return report
        finally:
            if teardown is not None:
                await teardown()

    async def _run_loop(
        self, run_id: int, targets: list[EvaluationTarget], evaluator: SiteEvaluator
    ) -> EvaluationRunStatus:
        semaphore = asyncio.Semaphore(self._settings.crawler_concurrency)
        throttle = HostThrottle(self._settings.host_min_interval_s)
        total = len(targets)
        counter = {"done": 0}
        aborted = False

        async def worker(index: int, target: EvaluationTarget) -> EvaluationOutcome:
            # A espera pelo servidor fica fora do semaforo: não ocupa vaga de quem
            # pode avaliar outro servidor, nem conta no timeout da avaliação.
            async with throttle.slot(target.url), semaphore:
                logger.info("[%03d/%03d] %s -> %s", index, total, target.name, target.url or "-")
                try:
                    return await evaluator.evaluate(target)
                except (KeyboardInterrupt, asyncio.CancelledError):
                    raise
                except Exception as exc:  # noqa: BLE001 - isolamento total por município
                    crawl_error = classify_exception(exc)
                    logger.exception("avaliador falhou para %s (isolado)", target.slug)
                    return EvaluationOutcome(
                        target=target,
                        status=crawl_error.status,
                        error_type=crawl_error.error_type,
                        error_message=crawl_error.message[:4000],
                    )

        tasks = [asyncio.create_task(worker(i, t)) for i, t in enumerate(targets, start=1)]
        try:
            for coro in asyncio.as_completed(tasks):
                outcome = await coro
                self._persist(run_id, outcome, counter, total)
        except (KeyboardInterrupt, asyncio.CancelledError):
            aborted = True
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            logger.warning("execucao interrompida pelo usuario; marcada como ABORTED")

        return EvaluationRunStatus.ABORTED if aborted else EvaluationRunStatus.COMPLETED

    def _persist(
        self, run_id: int, outcome: EvaluationOutcome, counter: dict, total: int
    ) -> None:
        try:
            with session_scope(self._database_url) as session:
                EvaluationRepository(session, self._settings).persist_outcome(run_id, outcome)
        except Exception:  # noqa: BLE001 - persistir falha não pode derrubar a run
            logger.exception(
                "falha ao persistir %s; gravando registro minimo de erro (execucao continua)",
                outcome.target.slug,
            )
            self._persist_fallback(run_id, outcome)
            return
        counter["done"] += 1
        n = outcome.normalized
        summary = (
            f"violations={n.violations_count} incomplete={n.incomplete_count} "
            f"passes={n.passes_count}" if n else f"status={outcome.status.value}"
        )
        logger.info(
            "  ok %03d/%03d %s [%s] %s (%sms)",
            counter["done"], total, outcome.target.name, outcome.status.value,
            summary, outcome.duration_ms,
        )

    def _persist_fallback(self, run_id: int, outcome: EvaluationOutcome) -> None:
        """Ultimo recurso quando a gravação normal falha (ex.: payload bruto
        não serializável). Grava sem raw_payload/normalized, para não repetir
        a mesma falha, apenas para o município não desaparecer do relatório
        da execução nem ficar invisível para 'retry-failed'."""
        fallback = EvaluationOutcome(
            target=outcome.target,
            status=SiteEvaluationStatus.UNKNOWN_ERROR,
            requested_url=outcome.requested_url,
            final_url=outcome.final_url,
            http_status=outcome.http_status,
            started_at=outcome.started_at,
            finished_at=outcome.finished_at,
            duration_ms=outcome.duration_ms,
            attempts=outcome.attempts,
            error_type="persist_failed",
            error_message=(
                f"avaliacao concluida (status original={outcome.status.value}) mas "
                "falhou ao persistir o resultado completo; ver logs para detalhe"
            ),
        )
        try:
            with session_scope(self._database_url) as session:
                EvaluationRepository(session, self._settings).persist_outcome(run_id, fallback)
        except Exception:  # noqa: BLE001 - mesmo o fallback pode falhar; não há mais o que tentar
            logger.exception(
                "fallback de persistencia tambem falhou para %s; municipio ficara "
                "sem registro nesta execucao",
                outcome.target.slug,
            )

    async def _ensure_evaluator(self):
        if self._evaluator is not None:
            return self._evaluator, None
        # Falha antes de abrir o navegador ou criar a execução se o axe-core
        # vendorizado faltar ou não for a versão configurada.
        AxeSource(self._settings).load()
        manager = BrowserManager(self._settings)
        await manager.__aenter__()
        self._own_browser = manager
        evaluator = PlaywrightSiteEvaluator(manager, settings=self._settings)

        async def teardown() -> None:
            await manager.__aexit__(None, None, None)
            self._own_browser = None

        return evaluator, teardown
