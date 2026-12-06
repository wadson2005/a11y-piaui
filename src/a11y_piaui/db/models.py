"""Modelo de dados do pipeline.

Camadas (mantidas separadas de proposito, ver docs/MODELO_DE_DADOS.md):

1. Entidades permanentes    -> Municipality, MunicipalitySite, UrlCandidate
2. Execução                 -> EvaluationRun
3. Resultado da execução    -> SiteEvaluation (nunca sobrescreve; histórico)
4. Dados brutos do axe-core -> RawAxeResult (payload integral, gzip)
5. Dados normalizados       -> RuleResult, RuleResultNode
6. Interpretação acadêmica  -> WcagCriterion (dado do sistema, NÃO do axe-core)

Métricas derivadas NÃO são materializadas: são sempre recalculáveis a partir
das camadas 3-5 (ver a11y_piaui.metrics).
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import JSON

from a11y_piaui.db.base import Base, EnumStr
from a11y_piaui.enums import (
    CandidateStatus,
    CheckStatus,
    CollectionStatus,
    ConfirmationStatus,
    EvaluationRunStatus,
    ResultGroup,
    RunTrigger,
    SiteEvaluationStatus,
    UrlSource,
)


def _utcnow() -> datetime:
    return datetime.now(UTC)


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )


# ---------------------------------------------------------------------------
# 1. Entidades permanentes
# ---------------------------------------------------------------------------
class Municipality(TimestampMixin, Base):
    """Municipio do Piauí. Fonte: API de localidades do IBGE (UF 22)."""

    __tablename__ = "municipalities"

    id: Mapped[int] = mapped_column(primary_key=True)
    ibge_code: Mapped[int] = mapped_column(Integer, unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    slug: Mapped[str] = mapped_column(String(160), unique=True, nullable=False, index=True)
    microregion: Mapped[str | None] = mapped_column(String(160))
    mesoregion: Mapped[str | None] = mapped_column(String(160))

    site: Mapped[MunicipalitySite | None] = relationship(
        back_populates="municipality", uselist=False, cascade="all, delete-orphan"
    )
    url_candidates: Mapped[list[UrlCandidate]] = relationship(
        back_populates="municipality", cascade="all, delete-orphan"
    )
    evaluations: Mapped[list[SiteEvaluation]] = relationship(back_populates="municipality")

    def __repr__(self) -> str:  # pragma: no cover - debug only
        return f"<Municipality {self.ibge_code} {self.name!r}>"


class MunicipalitySite(TimestampMixin, Base):
    """Catalogo: URL oficial corrente do portal do município e seu estado.

    Uma linha por município. O histórico de candidatas fica em UrlCandidate;
    o histórico de avaliações fica em SiteEvaluation.
    """

    __tablename__ = "municipality_sites"

    id: Mapped[int] = mapped_column(primary_key=True)
    municipality_id: Mapped[int] = mapped_column(
        ForeignKey("municipalities.id", ondelete="CASCADE"), unique=True, nullable=False
    )

    url: Mapped[str | None] = mapped_column(String(500))
    url_source: Mapped[UrlSource] = mapped_column(
        EnumStr(UrlSource), default=UrlSource.UNKNOWN, nullable=False
    )

    # --- Eixo 1: discovery_score (pontuação da evidência, 0-1) --------------
    url_confidence: Mapped[float | None] = mapped_column(Float)

    # --- Eixo 2: validation_status (verificação HTTP, sem navegador) --------
    last_check_status: Mapped[CheckStatus] = mapped_column(
        EnumStr(CheckStatus), default=CheckStatus.NEVER_CHECKED, nullable=False
    )
    last_check_http_status: Mapped[int | None] = mapped_column(Integer)
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    final_url: Mapped[str | None] = mapped_column(String(500))

    # --- Eixo 3: confirmation_status (a URL e OFICIAL da prefeitura?) -------
    # INDEPENDENTE do score. Score >= limiar => no máximo AUTO_SELECTED.
    confirmation_status: Mapped[ConfirmationStatus] = mapped_column(
        EnumStr(ConfirmationStatus), default=ConfirmationStatus.NO_URL, nullable=False, index=True
    )
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    confirmation_source: Mapped[str | None] = mapped_column(String(300))

    # Conveniência derivada de confirmation_status (facilita filtros/CLI).
    needs_manual_review: Mapped[bool] = mapped_column(default=False, nullable=False)
    collection_status: Mapped[CollectionStatus] = mapped_column(
        EnumStr(CollectionStatus), default=CollectionStatus.PENDING, nullable=False, index=True
    )
    last_evaluated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    notes: Mapped[str | None] = mapped_column(Text)

    municipality: Mapped[Municipality] = relationship(back_populates="site")


class UrlCandidate(TimestampMixin, Base):
    """Rastro de auditoria da descoberta de URLs (procedência).

    Guarda toda URL candidata encontrada para o município, com fonte, consulta,
    resultado da validação e pontuação de confiança. Não inventa URLs: registra
    o que foi tentado e por que foi (ou não) promovida ao catalogo.
    """

    __tablename__ = "url_candidates"
    __table_args__ = (
        UniqueConstraint("municipality_id", "url", name="uq_candidate_municipality_url"),
        Index("ix_candidate_selected", "municipality_id", "selected"),
        Index("ix_candidate_status", "municipality_id", "status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    municipality_id: Mapped[int] = mapped_column(
        ForeignKey("municipalities.id", ondelete="CASCADE"), nullable=False
    )

    url: Mapped[str] = mapped_column(String(500), nullable=False)
    source: Mapped[UrlSource] = mapped_column(EnumStr(UrlSource), nullable=False)
    search_query: Mapped[str | None] = mapped_column(String(300))
    search_rank: Mapped[int | None] = mapped_column(Integer)
    discovered_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )

    # Eixo 2: validação HTTP
    validated: Mapped[bool] = mapped_column(default=False, nullable=False)
    validation_status: Mapped[CheckStatus] = mapped_column(
        EnumStr(CheckStatus), default=CheckStatus.NEVER_CHECKED, nullable=False
    )
    http_status: Mapped[int | None] = mapped_column(Integer)
    final_url: Mapped[str | None] = mapped_column(String(500))
    page_title: Mapped[str | None] = mapped_column(String(500))

    # Eixo 1: pontuação da evidência
    confidence: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    score_breakdown: Mapped[dict | None] = mapped_column(JSON)

    # Ciclo de vida da candidata (eixo separado do score e da validação)
    status: Mapped[CandidateStatus] = mapped_column(
        EnumStr(CandidateStatus), default=CandidateStatus.CANDIDATE, nullable=False
    )
    selected: Mapped[bool] = mapped_column(default=False, nullable=False)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reason: Mapped[str | None] = mapped_column(Text)

    municipality: Mapped[Municipality] = relationship(back_populates="url_candidates")


# ---------------------------------------------------------------------------
# 6. Camada de interpretação acadêmica (dado do sistema, não do axe-core)
# ---------------------------------------------------------------------------
class WcagCriterion(TimestampMixin, Base):
    """Mapeamento tag do axe-core -> critério de sucesso WCAG.

    Curado pelo sistema a partir da especificação do W3C. Mantido SEPARADO do
    resultado do axe-core: as tags originais permanecem em RuleResult.tags e
    esta tabela e apenas uma camada de leitura para análises por criterio/nivel.
    """

    __tablename__ = "wcag_criteria"

    id: Mapped[int] = mapped_column(primary_key=True)
    axe_tag: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    wcag_version: Mapped[str] = mapped_column(String(8), nullable=False)
    success_criterion: Mapped[str] = mapped_column(String(16), nullable=False)
    level: Mapped[str] = mapped_column(String(4), nullable=False)  # A / AA / AAA
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    source: Mapped[str] = mapped_column(String(200), nullable=False)
    source_url: Mapped[str | None] = mapped_column(String(300))
    retrieved_at: Mapped[str | None] = mapped_column(String(20))  # ISO date


# ---------------------------------------------------------------------------
# 2. Execução da avaliação
# ---------------------------------------------------------------------------
class EvaluationRun(TimestampMixin, Base):
    """Uma execução (batch) do pipeline de avaliação, com identidade própria.

    Reexecutar o pipeline cria um novo EvaluationRun; nunca sobrescreve o
    anterior. Guarda snapshot de configuração e versões das ferramentas para
    reprodutibilidade.
    """

    __tablename__ = "evaluation_runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    label: Mapped[str | None] = mapped_column(String(120))
    trigger: Mapped[RunTrigger] = mapped_column(EnumStr(RunTrigger), nullable=False)
    status: Mapped[EvaluationRunStatus] = mapped_column(
        EnumStr(EvaluationRunStatus),
        default=EvaluationRunStatus.RUNNING,
        nullable=False,
        index=True,
    )
    parent_run_id: Mapped[int | None] = mapped_column(ForeignKey("evaluation_runs.id"))

    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    config_snapshot: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    tool_versions: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)

    total_targets: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    completed_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    failed_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    skipped_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text)

    site_evaluations: Mapped[list[SiteEvaluation]] = relationship(
        back_populates="run", cascade="all, delete-orphan"
    )


# ---------------------------------------------------------------------------
# 3. Resultado de um município dentro de uma execução (histórico)
# ---------------------------------------------------------------------------
class SiteEvaluation(TimestampMixin, Base):
    """Avaliação de um município em uma execução. Registro histórico imutável.

    ``UniqueConstraint(run_id, municipality_id)`` garante idempotência dentro
    de uma execução (permite retomar) sem impedir novo registro em execução
    futura.
    """

    __tablename__ = "site_evaluations"
    __table_args__ = (
        UniqueConstraint("run_id", "municipality_id", name="uq_eval_run_municipality"),
        Index("ix_eval_status", "run_id", "status"),
        Index("ix_eval_municipality", "municipality_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(
        ForeignKey("evaluation_runs.id", ondelete="CASCADE"), nullable=False
    )
    municipality_id: Mapped[int] = mapped_column(
        ForeignKey("municipalities.id", ondelete="CASCADE"), nullable=False
    )

    requested_url: Mapped[str | None] = mapped_column(String(500))
    final_url: Mapped[str | None] = mapped_column(String(500))
    status: Mapped[SiteEvaluationStatus] = mapped_column(
        EnumStr(SiteEvaluationStatus), nullable=False, index=True
    )
    http_status: Mapped[int | None] = mapped_column(Integer)

    # Snapshot do grau de confirmação da URL NO MOMENTO da avaliação
    # (reprodutibilidade: a análise sabe se a URL era confirmada ou auto-selecionada).
    site_confirmation_status: Mapped[ConfirmationStatus | None] = mapped_column(
        EnumStr(ConfirmationStatus)
    )

    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    duration_ms: Mapped[int | None] = mapped_column(Integer)
    attempts: Mapped[int] = mapped_column(Integer, default=1, nullable=False)

    error_type: Mapped[str | None] = mapped_column(String(40))
    error_message: Mapped[str | None] = mapped_column(Text)

    page_title: Mapped[str | None] = mapped_column(String(500))
    axe_version: Mapped[str | None] = mapped_column(String(20))
    user_agent: Mapped[str | None] = mapped_column(String(400))
    viewport: Mapped[str | None] = mapped_column(String(20))
    # Certificado SSL inválido (página avaliada ignorando o erro de certificado)
    ssl_invalid: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="0", nullable=False
    )
    # Exclusão manual: o axe-core rodou, mas a verificação manual
    # mostrou que a página não é o portal (erro, migração, indisponibilidade). O resultado
    # bruto fica preservado; as métricas ignoram a avaliação e a presença digital
    # a classifica como (c) indisponível.
    manual_exclusion_reason: Mapped[str | None] = mapped_column(Text)
    manual_exclusion_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    # Contagens agregadas (recalculáveis a partir dos dados brutos/normalizados;
    # materializadas aqui apenas para consulta rápida).
    violations_count: Mapped[int | None] = mapped_column(Integer)
    incomplete_count: Mapped[int | None] = mapped_column(Integer)
    passes_count: Mapped[int | None] = mapped_column(Integer)
    inapplicable_count: Mapped[int | None] = mapped_column(Integer)
    violation_nodes_count: Mapped[int | None] = mapped_column(Integer)

    run: Mapped[EvaluationRun] = relationship(back_populates="site_evaluations")
    municipality: Mapped[Municipality] = relationship(back_populates="evaluations")
    raw_result: Mapped[RawAxeResult | None] = relationship(
        back_populates="site_evaluation", uselist=False, cascade="all, delete-orphan"
    )
    rule_results: Mapped[list[RuleResult]] = relationship(
        back_populates="site_evaluation", cascade="all, delete-orphan"
    )


# ---------------------------------------------------------------------------
# 4. Dados brutos do axe-core
# ---------------------------------------------------------------------------
class RawAxeResult(TimestampMixin, Base):
    """Payload integral retornado por ``axe.run()``, preservado sem redução.

    ``payload_gzip`` quando RAW_STORAGE=db; ``file_path`` quando RAW_STORAGE=file.
    Sempre e possível reconstruir qualquer análise a partir daqui.
    """

    __tablename__ = "raw_axe_results"

    id: Mapped[int] = mapped_column(primary_key=True)
    site_evaluation_id: Mapped[int] = mapped_column(
        ForeignKey("site_evaluations.id", ondelete="CASCADE"), unique=True, nullable=False
    )

    payload_gzip: Mapped[bytes | None] = mapped_column(LargeBinary)
    file_path: Mapped[str | None] = mapped_column(String(500))
    payload_bytes: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    sha256: Mapped[str | None] = mapped_column(String(64))

    axe_test_engine: Mapped[dict | None] = mapped_column(JSON)
    axe_test_environment: Mapped[dict | None] = mapped_column(JSON)
    axe_timestamp: Mapped[str | None] = mapped_column(String(40))

    site_evaluation: Mapped[SiteEvaluation] = relationship(back_populates="raw_result")


# ---------------------------------------------------------------------------
# 5. Dados normalizados (consultáveis)
# ---------------------------------------------------------------------------
class RuleResult(TimestampMixin, Base):
    """Uma regra do axe-core dentro de um grupo de resultado de uma avaliação."""

    __tablename__ = "rule_results"
    __table_args__ = (
        Index("ix_rule_group", "result_group", "rule_id"),
        Index("ix_rule_eval", "site_evaluation_id", "result_group"),
        Index("ix_rule_impact", "impact"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    site_evaluation_id: Mapped[int] = mapped_column(
        ForeignKey("site_evaluations.id", ondelete="CASCADE"), nullable=False
    )

    result_group: Mapped[ResultGroup] = mapped_column(EnumStr(ResultGroup), nullable=False)
    rule_id: Mapped[str] = mapped_column(String(80), nullable=False)
    impact: Mapped[str | None] = mapped_column(String(12))
    description: Mapped[str | None] = mapped_column(Text)
    help: Mapped[str | None] = mapped_column(Text)
    help_url: Mapped[str | None] = mapped_column(String(500))
    tags: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    nodes_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    site_evaluation: Mapped[SiteEvaluation] = relationship(back_populates="rule_results")
    nodes: Mapped[list[RuleResultNode]] = relationship(
        back_populates="rule_result", cascade="all, delete-orphan"
    )


class RuleResultNode(TimestampMixin, Base):
    """Um no do DOM afetado por uma regra.

    Por padrão normalizamos apenas nós de ``violations`` e ``incomplete``
    (NORMALIZE_PASS_NODES controla o resto). Os demais permanecem no bruto.
    """

    __tablename__ = "rule_result_nodes"
    __table_args__ = (Index("ix_node_rule", "rule_result_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    rule_result_id: Mapped[int] = mapped_column(
        ForeignKey("rule_results.id", ondelete="CASCADE"), nullable=False
    )

    target: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    html: Mapped[str | None] = mapped_column(Text)
    html_truncated: Mapped[bool] = mapped_column(default=False, nullable=False)
    impact: Mapped[str | None] = mapped_column(String(12))
    failure_summary: Mapped[str | None] = mapped_column(Text)
    check_messages: Mapped[dict | None] = mapped_column(JSON)

    rule_result: Mapped[RuleResult] = relationship(back_populates="nodes")
