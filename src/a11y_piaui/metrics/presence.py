"""Classificação de presença digital dos municípios (camada de interpretação).

Critérios (metodologia do TCC):

(a) ``avaliado``: a homepage foi carregada e o axe-core executou. Portais com
    certificado SSL inválido entram aqui, marcados com ``ssl_invalid``.
(b) ``sem_site_identificado``: nenhuma URL oficial encontrada (descoberta
    automática + revisão manual), ou URL rejeitada na revisão.
(c) ``indisponivel``: URL identificada, mas o acesso falhou (DNS, conexão,
    timeout, certificado, HTTP 404/5xx...) em pelo menos DUAS tentativas feitas
    em DIAS distintos (execução original + ``evaluate retry-failed``); ou a
    página carregou, mas a verificação manual mostrou que ela não é o
    portal (erro, migração, serviço indisponível) e a excluiu (
    ``evaluate exclude``).
(d) ``bloqueio_acesso_automatizado``: o servidor recusou o acesso automatizado
    (bloqueio, HTTP 401/403/429). Deve ser conferido em navegador comum; e
    limitação do método, não ausência de portal.

Situações transitorias, que devem ser zeradas antes da análise final:
``indisponivel_aguarda_2a_tentativa``, ``url_pendente_de_revisao``,
``erro_da_ferramenta`` e ``nao_avaliado_na_execucao``.

As datas são comparadas em UTC.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from a11y_piaui.db.models import EvaluationRun, Municipality, MunicipalitySite, SiteEvaluation
from a11y_piaui.enums import ConfirmationStatus, PresenceCategory, SiteEvaluationStatus

S = SiteEvaluationStatus

# Falhas atribuíveis ao SITE (indisponibilidade)
_SITE_FAILURES = {
    S.DNS_ERROR, S.CONNECTION_ERROR, S.TIMEOUT, S.SSL_ERROR, S.HTTP_ERROR,
    S.LOAD_FAILED, S.NO_DIGITAL_PRESENCE,
}
# Falhas atribuíveis a FERRAMENTA (reexecutar)
_TOOL_FAILURES = {S.AXE_FAILED, S.BROWSER_ERROR, S.UNKNOWN_ERROR}
_BLOCK_HTTP = {401, 403, 429}
_NO_URL_CONFIRMATION = {ConfirmationStatus.NO_URL, ConfirmationStatus.REJECTED}


@dataclass(slots=True)
class PresenceReport:
    run_ids: list[int]
    rows: list[dict] = field(default_factory=list)

    @property
    def counts(self) -> dict[str, int]:
        c = Counter(r["categoria"] for r in self.rows)
        return {cat.value: c.get(cat.value, 0) for cat in PresenceCategory}

    @property
    def ssl_invalid_count(self) -> int:
        return sum(1 for r in self.rows if r["ssl_invalid"])

    @property
    def pending(self) -> int:
        """Municipios em situação transitória (resolver antes da análise final)."""
        transient = {
            PresenceCategory.AGUARDA_2A_TENTATIVA.value,
            PresenceCategory.URL_PENDENTE_REVISAO.value,
            PresenceCategory.ERRO_FERRAMENTA.value,
            PresenceCategory.NAO_AVALIADO.value,
        }
        return sum(1 for r in self.rows if r["categoria"] in transient)


def run_chain(session: Session, run_id: int) -> list[int]:
    """A execução e todas as suas repescagens (``parent_run_id``), em ordem."""
    chain = [run_id]
    frontier = [run_id]
    while frontier:
        children = session.scalars(
            select(EvaluationRun.id).where(EvaluationRun.parent_run_id.in_(frontier))
        ).all()
        frontier = [c for c in children if c not in chain]
        chain.extend(frontier)
    return sorted(chain)


def _when(ev: SiteEvaluation) -> datetime:
    # SQLite devolve datas sem fuso; objetos ainda na sessão as tem com fuso (UTC)
    when = ev.started_at or ev.created_at
    return when.replace(tzinfo=UTC) if when.tzinfo is None else when


def _classify(
    site: MunicipalitySite | None, evals: list[SiteEvaluation]
) -> tuple[PresenceCategory, SiteEvaluation | None, int, int]:
    """Retorna (categoria, avaliação final, n de falhas do site, dias distintos)."""
    if not evals:
        if site is None or site.url is None or site.confirmation_status in _NO_URL_CONFIRMATION:
            return PresenceCategory.SEM_SITE, None, 0, 0
        return PresenceCategory.NAO_AVALIADO, None, 0, 0

    final = max(evals, key=lambda e: (_when(e), e.id))
    site_failures = [e for e in evals if e.status in _SITE_FAILURES]
    days = len({_when(e).date() for e in site_failures if _when(e) is not None})
    unconfirmed = final.site_confirmation_status in (
        ConfirmationStatus.NEEDS_MANUAL_REVIEW, ConfirmationStatus.NO_URL
    )

    if final.status is S.SKIPPED_NO_URL:
        return PresenceCategory.SEM_SITE, final, 0, 0
    if unconfirmed:
        # URL de baixa confiança: nem o sucesso nem a falha são evidência válida
        return PresenceCategory.URL_PENDENTE_REVISAO, final, len(site_failures), days
    if final.status is S.SUCCESS and final.manual_exclusion_reason:
        return PresenceCategory.INDISPONIVEL, final, len(site_failures), days
    if final.status is S.SUCCESS:
        return PresenceCategory.AVALIADO, final, len(site_failures), days
    if final.status is S.BLOCKED or (
        final.status is S.HTTP_ERROR and final.http_status in _BLOCK_HTTP
    ):
        return PresenceCategory.BLOQUEIO, final, len(site_failures), days
    if final.status in _TOOL_FAILURES:
        return PresenceCategory.ERRO_FERRAMENTA, final, len(site_failures), days
    if final.status in _SITE_FAILURES:
        if len(site_failures) >= 2 and days >= 2:
            return PresenceCategory.INDISPONIVEL, final, len(site_failures), days
        return PresenceCategory.AGUARDA_2A_TENTATIVA, final, len(site_failures), days
    return PresenceCategory.ERRO_FERRAMENTA, final, len(site_failures), days


def presence_report(session: Session, run_id: int) -> PresenceReport:
    """Classifica TODOS os municípios do catalogo a partir da execução ``run_id``
    e de suas repescagens."""
    chain = run_chain(session, run_id)
    evals_by_mun: dict[int, list[SiteEvaluation]] = {}
    for ev in session.scalars(select(SiteEvaluation).where(SiteEvaluation.run_id.in_(chain))):
        evals_by_mun.setdefault(ev.municipality_id, []).append(ev)

    report = PresenceReport(run_ids=chain)
    stmt = (
        select(Municipality, MunicipalitySite)
        .outerjoin(MunicipalitySite, MunicipalitySite.municipality_id == Municipality.id)
        .order_by(Municipality.name)
    )
    for mun, site in session.execute(stmt):
        evals = evals_by_mun.get(mun.id, [])
        category, final, failures, days = _classify(site, evals)
        report.rows.append(
            {
                "ibge_code": mun.ibge_code,
                "municipio": mun.name,
                "slug": mun.slug,
                "categoria": category.value,
                "url": (final.requested_url if final else None) or (site.url if site else None)
                or "",
                "status_final": final.status.value if final else "",
                "http_status": final.http_status if final and final.http_status else "",
                "ssl_invalid": int(bool(final and final.ssl_invalid)),
                "url_confirmacao": (
                    final.site_confirmation_status.value
                    if final and final.site_confirmation_status
                    else (site.confirmation_status.value if site else "")
                ),
                "avaliacoes": len(evals),
                "falhas_de_acesso": failures,
                "dias_distintos_com_falha": days,
                "exclusao_manual": (final.manual_exclusion_reason or "") if final else "",
            }
        )
    return report


PRESENCE_COLUMNS = [
    "ibge_code", "municipio", "slug", "categoria", "url", "status_final", "http_status",
    "ssl_invalid", "url_confirmacao", "avaliacoes", "falhas_de_acesso",
    "dias_distintos_com_falha", "exclusao_manual",
]
