"""Objetos de transferencia (DTOs) entre as camadas do pipeline.

Mantem crawler / normalizacao / persistencia desacoplados: o crawler produz um
``EvaluationOutcome`` puro (sem ORM), a persistencia mapeia para o banco.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from a11y_piaui.enums import ResultGroup, SiteEvaluationStatus


@dataclass(slots=True)
class EvaluationTarget:
    """Alvo de avaliacao (um municipio + a URL a acessar)."""

    municipality_id: int
    ibge_code: int
    name: str
    slug: str
    url: str | None


@dataclass(slots=True)
class NormalizedNode:
    target: list
    html: str | None
    html_truncated: bool
    impact: str | None
    failure_summary: str | None
    check_messages: dict | None


@dataclass(slots=True)
class NormalizedRule:
    result_group: ResultGroup
    rule_id: str
    impact: str | None
    description: str | None
    help: str | None
    help_url: str | None
    tags: list[str]
    nodes_count: int
    nodes: list[NormalizedNode] = field(default_factory=list)


@dataclass(slots=True)
class NormalizedAxeResult:
    rules: list[NormalizedRule]
    violations_count: int
    incomplete_count: int
    passes_count: int
    inapplicable_count: int
    violation_nodes_count: int


@dataclass(slots=True)
class EvaluationOutcome:
    """Resultado completo da avaliacao de um alvo, pronto para persistir."""

    target: EvaluationTarget
    status: SiteEvaluationStatus

    requested_url: str | None = None
    final_url: str | None = None
    http_status: int | None = None

    started_at: datetime | None = None
    finished_at: datetime | None = None
    duration_ms: int | None = None
    attempts: int = 1

    error_type: str | None = None
    error_message: str | None = None

    page_title: str | None = None
    axe_version: str | None = None
    user_agent: str | None = None
    viewport: str | None = None

    raw_payload: dict | None = None
    normalized: NormalizedAxeResult | None = None

    # Certificado SSL invalido detectado na 1a tentativa; a avaliacao foi refeita
    # ignorando o erro de certificado (ver config.ssl_fallback).
    ssl_invalid: bool = False
