"""Repositorios: unico ponto de acesso de escrita/leitura ao banco.

Isola o restante do codigo do ORM e concentra as regras de idempotencia:

* ``MunicipalityRepository.upsert_from_ibge`` -> re-rodar a descoberta nao duplica.
* ``EvaluationRepository.persist_outcome``   -> uma nova execucao gera novo
  ``SiteEvaluation``; dentro da MESMA execucao, o par (run, municipio) e unico
  (permite retomar sem duplicar).
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from a11y_piaui.config import Settings, get_settings
from a11y_piaui.db.models import (
    EvaluationRun,
    Municipality,
    MunicipalitySite,
    RawAxeResult,
    RuleResult,
    RuleResultNode,
    SiteEvaluation,
)
from a11y_piaui.dto import EvaluationOutcome, EvaluationTarget
from a11y_piaui.enums import (
    CollectionStatus,
    ConfirmationStatus,
    EvaluationRunStatus,
    ResultGroup,
    RunTrigger,
    SiteEvaluationStatus,
)
from a11y_piaui.logging_conf import get_logger
from a11y_piaui.persistence.raw_store import RawResultStore

logger = get_logger(__name__)

_FAILURE_STATUSES = {
    SiteEvaluationStatus.LOAD_FAILED,
    SiteEvaluationStatus.AXE_FAILED,
    SiteEvaluationStatus.TIMEOUT,
    SiteEvaluationStatus.DNS_ERROR,
    SiteEvaluationStatus.SSL_ERROR,
    SiteEvaluationStatus.HTTP_ERROR,
    SiteEvaluationStatus.CONNECTION_ERROR,
    SiteEvaluationStatus.BLOCKED,
    SiteEvaluationStatus.BROWSER_ERROR,
    SiteEvaluationStatus.UNKNOWN_ERROR,
}


class MunicipalityRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def upsert_from_ibge(self, *, ibge_code: int, name: str, slug: str,
                         microregion: str | None = None,
                         mesoregion: str | None = None) -> tuple[Municipality, bool]:
        """Insere ou atualiza um municipio pela chave natural (ibge_code)."""
        municipality = self.session.scalar(
            select(Municipality).where(Municipality.ibge_code == ibge_code)
        )
        created = False
        if municipality is None:
            municipality = Municipality(ibge_code=ibge_code, name=name, slug=slug)
            self.session.add(municipality)
            self.session.flush()
            municipality.site = MunicipalitySite(municipality_id=municipality.id)
            created = True
        municipality.name = name
        municipality.slug = slug
        municipality.microregion = microregion
        municipality.mesoregion = mesoregion
        if municipality.site is None:
            municipality.site = MunicipalitySite(municipality_id=municipality.id)
        return municipality, created

    def get_by_slug(self, slug: str) -> Municipality | None:
        return self.session.scalar(select(Municipality).where(Municipality.slug == slug))

    def count(self) -> int:
        return self.session.scalar(select(func.count()).select_from(Municipality)) or 0

    def list_all(self) -> list[Municipality]:
        return list(self.session.scalars(select(Municipality).order_by(Municipality.name)))

    def targets_for_evaluation(
        self, *, only_slugs: list[str] | None = None, only_confirmed: bool = False
    ) -> list[EvaluationTarget]:
        """Alvos de uma execucao.

        Por padrao inclui todos os municipios: os com URL (confirmada
        manualmente OU auto-selecionada) e tambem os sem URL (registrados como
        SKIPPED_NO_URL), pois o diagnostico de "presenca digital" faz parte do
        resultado do TCC. O grau de confirmacao e gravado em cada avaliacao
        (``site_confirmation_status``), permitindo filtrar na analise.

        ``only_confirmed=True`` restringe a URLs ``MANUALLY_CONFIRMED`` (passada
        oficial estrita).
        """
        stmt = (
            select(Municipality, MunicipalitySite)
            .join(MunicipalitySite, MunicipalitySite.municipality_id == Municipality.id)
            .order_by(Municipality.name)
        )
        if only_slugs:
            stmt = stmt.where(Municipality.slug.in_(only_slugs))
        if only_confirmed:
            stmt = stmt.where(
                MunicipalitySite.confirmation_status == ConfirmationStatus.MANUALLY_CONFIRMED
            )

        targets: list[EvaluationTarget] = []
        for municipality, site in self.session.execute(stmt):
            targets.append(
                EvaluationTarget(
                    municipality_id=municipality.id,
                    ibge_code=municipality.ibge_code,
                    name=municipality.name,
                    slug=municipality.slug,
                    url=site.url,
                )
            )
        return targets


class EvaluationRepository:
    def __init__(self, session: Session, settings: Settings | None = None) -> None:
        self.session = session
        self._settings = settings or get_settings()
        self._raw_store = RawResultStore(self._settings)

    # --- Execucao (run) --------------------------------------------------
    def create_run(
        self, *, trigger: RunTrigger, total_targets: int, label: str | None = None,
        parent_run_id: int | None = None, tool_versions: dict | None = None,
    ) -> EvaluationRun:
        run = EvaluationRun(
            trigger=trigger,
            label=label,
            parent_run_id=parent_run_id,
            status=EvaluationRunStatus.RUNNING,
            total_targets=total_targets,
            config_snapshot=self._config_snapshot(),
            tool_versions=tool_versions or {},
        )
        self.session.add(run)
        self.session.flush()
        return run

    def _config_snapshot(self) -> dict:
        s = self._settings
        return {
            "crawler_concurrency": s.crawler_concurrency,
            "host_min_interval_s": s.host_min_interval_s,
            "page_load_timeout_ms": s.page_load_timeout_ms,
            "load_state_timeout_ms": s.load_state_timeout_ms,
            "evaluation_timeout_ms": s.evaluation_timeout_ms,
            "settle_ms": s.settle_ms,
            "nav_retries": s.nav_retries,
            "viewport": f"{s.viewport_width}x{s.viewport_height}",
            "user_agent": s.user_agent,
            "browser": s.browser,
            "headless": s.headless,
            "store_passes": s.store_passes,
            "normalize_pass_nodes": s.normalize_pass_nodes,
            "node_html_max_chars": s.node_html_max_chars,
            "raw_storage": s.raw_storage.value,
            "axe_core_version": s.axe_core_version,
            "axe_run_tags": list(s.axe_run_tags),
            "browser_restart_every": s.browser_restart_every,
            "ssl_fallback": s.ssl_fallback,
            "scope": "homepage",
        }

    def get_run(self, run_id: int) -> EvaluationRun | None:
        return self.session.get(EvaluationRun, run_id)

    def latest_run(self) -> EvaluationRun | None:
        return self.session.scalars(
            select(EvaluationRun).order_by(EvaluationRun.id.desc()).limit(1)
        ).first()

    def finish_run(self, run: EvaluationRun, status: EvaluationRunStatus) -> None:
        run.status = status
        run.finished_at = datetime.now(UTC)
        counts = dict(
            self.session.execute(
                select(SiteEvaluation.status, func.count())
                .where(SiteEvaluation.run_id == run.id)
                .group_by(SiteEvaluation.status)
            ).all()
        )
        run.completed_count = sum(
            n for st, n in counts.items() if st == SiteEvaluationStatus.SUCCESS
        )
        run.failed_count = sum(n for st, n in counts.items() if st in _FAILURE_STATUSES)
        run.skipped_count = sum(
            n for st, n in counts.items()
            if st in (SiteEvaluationStatus.SKIPPED_NO_URL, SiteEvaluationStatus.NO_DIGITAL_PRESENCE)
        )

    def evaluated_municipality_ids(self, run_id: int) -> set[int]:
        rows = self.session.execute(
            select(SiteEvaluation.municipality_id).where(SiteEvaluation.run_id == run_id)
        ).scalars()
        return set(rows)

    def failed_targets_from_run(self, run_id: int) -> list[int]:
        rows = self.session.execute(
            select(SiteEvaluation.municipality_id)
            .where(SiteEvaluation.run_id == run_id, SiteEvaluation.status.in_(_FAILURE_STATUSES))
        ).scalars()
        return list(rows)

    def set_manual_exclusion(
        self, run_id: int, slug: str, reason: str | None
    ) -> SiteEvaluation:
        """Exclui (ou, com ``reason=None``, reinclui) a avaliacao final de um
        municipio na execucao ``run_id`` + repescagens (ADR-023).

        So vale para avaliacoes com sucesso: as demais ja nao entram nas
        metricas. O resultado bruto e normalizado nao e alterado.
        """
        from a11y_piaui.metrics.queries import final_evaluation_ids

        municipality = MunicipalityRepository(self.session).get_by_slug(slug)
        if municipality is None:
            raise ValueError(f"municipio nao encontrado: {slug}")
        evaluation = self.session.scalars(
            select(SiteEvaluation).where(
                SiteEvaluation.id.in_(final_evaluation_ids(self.session, run_id)),
                SiteEvaluation.municipality_id == municipality.id,
            )
        ).first()
        if evaluation is None:
            raise ValueError(f"{slug} nao foi avaliado na execucao {run_id}")
        if evaluation.status is not SiteEvaluationStatus.SUCCESS:
            raise ValueError(
                f"a avaliacao final de {slug} tem status {evaluation.status.value}; "
                "so avaliacoes com sucesso podem ser excluidas"
            )
        reason = reason.strip() if reason else None
        evaluation.manual_exclusion_reason = reason or None
        evaluation.manual_exclusion_at = datetime.now(UTC) if reason else None
        logger.info(
            "exclusao manual %s: %s (avaliacao %s, execucao %s)",
            "registrada" if reason else "removida", slug, evaluation.id, evaluation.run_id,
        )
        return evaluation

    # --- Resultado por municipio --------------------------------------
    def persist_outcome(self, run_id: int, outcome: EvaluationOutcome) -> SiteEvaluation:
        """Grava o resultado de um municipio dentro de uma execucao.

        Idempotente por (run_id, municipio): se ja existir, substitui o registro
        DAQUELA execucao (util ao retomar), preservando execucoes anteriores.
        """
        existing = self.session.scalar(
            select(SiteEvaluation).where(
                SiteEvaluation.run_id == run_id,
                SiteEvaluation.municipality_id == outcome.target.municipality_id,
            )
        )
        if existing is not None:
            self.session.delete(existing)
            self.session.flush()

        site = self.session.scalar(
            select(MunicipalitySite).where(
                MunicipalitySite.municipality_id == outcome.target.municipality_id
            )
        )

        normalized = outcome.normalized
        evaluation = SiteEvaluation(
            run_id=run_id,
            municipality_id=outcome.target.municipality_id,
            requested_url=outcome.requested_url,
            final_url=outcome.final_url,
            status=outcome.status,
            http_status=outcome.http_status,
            site_confirmation_status=site.confirmation_status if site else None,
            started_at=outcome.started_at,
            finished_at=outcome.finished_at,
            duration_ms=outcome.duration_ms,
            attempts=outcome.attempts,
            error_type=outcome.error_type,
            error_message=outcome.error_message,
            page_title=outcome.page_title,
            axe_version=outcome.axe_version,
            user_agent=outcome.user_agent,
            viewport=outcome.viewport,
            ssl_invalid=outcome.ssl_invalid,
            violations_count=normalized.violations_count if normalized else None,
            incomplete_count=normalized.incomplete_count if normalized else None,
            passes_count=normalized.passes_count if normalized else None,
            inapplicable_count=normalized.inapplicable_count if normalized else None,
            violation_nodes_count=normalized.violation_nodes_count if normalized else None,
        )
        self.session.add(evaluation)
        self.session.flush()

        if outcome.raw_payload is not None:
            self._persist_raw(evaluation, run_id, outcome)
        if normalized is not None:
            self._persist_normalized(evaluation, normalized)

        self._update_catalog(site, outcome)
        return evaluation

    def _persist_raw(
        self, evaluation: SiteEvaluation, run_id: int, outcome: EvaluationOutcome
    ) -> None:
        payload = outcome.raw_payload or {}
        stored = self._raw_store.store(
            payload, run_id=run_id, ibge_code=outcome.target.ibge_code
        )
        evaluation.raw_result = RawAxeResult(
            payload_gzip=stored.payload_gzip,
            file_path=stored.file_path,
            payload_bytes=stored.payload_bytes,
            sha256=stored.sha256,
            axe_test_engine=payload.get("testEngine"),
            axe_test_environment=payload.get("testEnvironment"),
            axe_timestamp=payload.get("timestamp"),
        )

    def _persist_normalized(self, evaluation: SiteEvaluation, normalized) -> None:  # noqa: ANN001
        for rule in normalized.rules:
            rule_row = RuleResult(
                site_evaluation_id=evaluation.id,
                result_group=ResultGroup(rule.result_group),
                rule_id=rule.rule_id,
                impact=rule.impact,
                description=rule.description,
                help=rule.help,
                help_url=rule.help_url,
                tags=list(rule.tags),
                nodes_count=rule.nodes_count,
            )
            self.session.add(rule_row)
            self.session.flush()
            for node in rule.nodes:
                self.session.add(
                    RuleResultNode(
                        rule_result_id=rule_row.id,
                        target=node.target,
                        html=node.html,
                        html_truncated=node.html_truncated,
                        impact=node.impact,
                        failure_summary=node.failure_summary,
                        check_messages=node.check_messages,
                    )
                )

    def _update_catalog(
        self, site: MunicipalitySite | None, outcome: EvaluationOutcome
    ) -> None:
        if site is None:
            return
        site.last_evaluated_at = outcome.finished_at or datetime.now(UTC)
        if outcome.status == SiteEvaluationStatus.SUCCESS:
            site.collection_status = CollectionStatus.EVALUATED
        elif outcome.status == SiteEvaluationStatus.SKIPPED_NO_URL:
            # ainda nao ha URL descoberta; segue pendente de descoberta/revisao
            site.collection_status = CollectionStatus.PENDING
        elif outcome.status in (
            SiteEvaluationStatus.NO_DIGITAL_PRESENCE,
            SiteEvaluationStatus.DNS_ERROR,
        ):
            # tinha URL candidata mas o dominio nao resolve / portal inexistente
            site.collection_status = CollectionStatus.NO_DIGITAL_PRESENCE
        else:
            site.collection_status = CollectionStatus.FAILED
