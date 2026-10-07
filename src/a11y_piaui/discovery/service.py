"""Orquestracao da descoberta: IBGE -> catalogo -> candidatas -> validacao -> selecao.

TRES EIXOS INDEPENDENTES (ver docs/DATA_MODEL.md, secao 1):

* discovery_score      -> ``url_confidence`` (site) / ``confidence`` (candidata)
* validation_status    -> ``last_check_status`` (site) / ``validation_status`` (candidata)
* confirmation_status  -> ``MunicipalitySite.confirmation_status`` (+ ``UrlCandidate.status``)

Um score acima do limiar torna a candidata ``SELECTED`` e o site
``AUTO_SELECTED`` (avaliavel), NUNCA ``MANUALLY_CONFIRMED``. So uma pessoa
confirma que a URL pertence a prefeitura (``set_manual_url`` / ``import_seed``).

Idempotente: re-executar atualiza timestamps e candidatas existentes sem
duplicar. Nada e "inventado" como oficial.
"""

from __future__ import annotations

import csv
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from a11y_piaui.config import Settings, get_settings
from a11y_piaui.db.models import Municipality, MunicipalitySite, UrlCandidate
from a11y_piaui.discovery.candidates import heuristic_candidates
from a11y_piaui.discovery.ibge import fetch_piaui_municipalities
from a11y_piaui.discovery.scoring import score_candidate
from a11y_piaui.discovery.search import (
    SearchProvider,
    get_search_provider,
    is_blocked,
    prefer_official,
    to_homepage,
)
from a11y_piaui.discovery.validator import validate_url
from a11y_piaui.enums import (
    CandidateStatus,
    CheckStatus,
    CollectionStatus,
    ConfirmationStatus,
    UrlSource,
)
from a11y_piaui.logging_conf import get_logger
from a11y_piaui.persistence.repositories import MunicipalityRepository

logger = get_logger(__name__)

# Quantidade de municipios do Piaui esperada (validada contra a fonte, nao
# tratada como verdade: divergencia gera apenas um aviso).
EXPECTED_PI_MUNICIPALITIES = 224

# confirmation_status que a descoberta automatica nao deve sobrescrever
_LOCKED_CONFIRMATION = {
    ConfirmationStatus.MANUALLY_CONFIRMED,
    ConfirmationStatus.REJECTED,
}


@dataclass(slots=True)
class IbgeSyncResult:
    created: int
    updated: int
    total: int
    matches_expected: bool


@dataclass(slots=True)
class DiscoveryResult:
    processed: int = 0
    auto_selected: int = 0      # score >= limiar (avaliavel, NAO confirmado)
    needs_review: int = 0       # score < limiar (aguarda humano)
    unresolved: int = 0         # nenhuma candidata plausivel
    manually_confirmed: int = 0  # ja confirmado antes; nao reprocessado
    details: list[dict] = field(default_factory=list)


def sync_ibge(session: Session, settings: Settings | None = None) -> IbgeSyncResult:
    settings = settings or get_settings()
    repo = MunicipalityRepository(session)
    fetched = fetch_piaui_municipalities(settings)
    created = updated = 0
    for item in fetched:
        _, was_created = repo.upsert_from_ibge(
            ibge_code=item.ibge_code,
            name=item.name,
            slug=item.slug,
            microregion=item.microregion,
            mesoregion=item.mesoregion,
        )
        created += was_created
        updated += not was_created
    session.flush()
    total = repo.count()
    matches = len(fetched) == EXPECTED_PI_MUNICIPALITIES
    if not matches:
        logger.warning(
            "IBGE retornou %d municipios; esperado ~%d. Verifique a fonte.",
            len(fetched), EXPECTED_PI_MUNICIPALITIES,
        )
    logger.info("IBGE sync: %d novos, %d atualizados, %d no total", created, updated, total)
    return IbgeSyncResult(created, updated, total, matches)


def _candidate_status(validation) -> CandidateStatus:  # noqa: ANN001
    """Ciclo de vida a partir da validacao HTTP (eixo separado do score)."""
    if validation.reachable and validation.status == CheckStatus.OK:
        return CandidateStatus.VALIDATED
    return CandidateStatus.DISCOVERED


def _reset_candidates_for_reprocess(session: Session, municipality_id: int) -> None:
    """Ao reprocessar um municipio, desmarca a selecao anterior.

    Sem isso, uma candidata que deixou de ser escolhida (ex.: agora esta na
    blocklist) ficaria com ``selected=True`` orfao. Nao toca em decisoes
    humanas (MANUALLY_CONFIRMED / REJECTED).
    """
    stale = session.scalars(
        select(UrlCandidate).where(
            UrlCandidate.municipality_id == municipality_id,
            UrlCandidate.status == CandidateStatus.SELECTED,
        )
    )
    for cand in stale:
        cand.selected = False
        cand.status = (
            CandidateStatus.VALIDATED
            if cand.validation_status == CheckStatus.OK
            else CandidateStatus.DISCOVERED
        )


def _upsert_candidate(
    session: Session,
    municipality: Municipality,
    url: str,
    source: UrlSource,
    *,
    validation,
    scored,
    search_query: str | None,
    search_rank: int | None,
) -> UrlCandidate:
    candidate = session.scalar(
        select(UrlCandidate).where(
            UrlCandidate.municipality_id == municipality.id, UrlCandidate.url == url
        )
    )
    if candidate is None:
        candidate = UrlCandidate(municipality_id=municipality.id, url=url, source=source)
        session.add(candidate)
    # nao reabrir candidatas ja decididas por humano
    if candidate.status in (CandidateStatus.MANUALLY_CONFIRMED, CandidateStatus.REJECTED):
        return candidate

    candidate.source = source
    candidate.search_query = search_query
    candidate.search_rank = search_rank
    candidate.discovered_at = datetime.now(UTC)
    candidate.validated = True
    candidate.validation_status = validation.status
    candidate.http_status = validation.http_status
    candidate.final_url = validation.final_url
    candidate.page_title = validation.page_title
    candidate.confidence = scored.confidence
    candidate.score_breakdown = scored.breakdown
    candidate.reason = scored.reason
    candidate.selected = False
    candidate.status = _candidate_status(validation)
    return candidate


def discover_urls(
    session: Session,
    *,
    only_slugs: list[str] | None = None,
    only_missing: bool = True,
    use_search: bool = True,
    max_search_hits: int = 4,
    settings: Settings | None = None,
    provider: SearchProvider | None = None,
    commit_each: bool = False,
) -> DiscoveryResult:
    """Descobre URLs. Com ``commit_each=True`` grava apos cada municipio
    (persistencia incremental -> a execucao pode ser retomada com
    ``only_missing=True``).
    """
    settings = settings or get_settings()
    provider = provider or (get_search_provider(settings) if use_search else None)
    threshold = settings.discovery_confidence_threshold
    delay_s = settings.discovery_request_delay_ms / 1000

    stmt = (
        select(Municipality, MunicipalitySite)
        .join(MunicipalitySite, MunicipalitySite.municipality_id == Municipality.id)
        .order_by(Municipality.name)
    )
    if only_slugs:
        stmt = stmt.where(Municipality.slug.in_(only_slugs))

    result = DiscoveryResult()
    for municipality, site in session.execute(stmt).all():
        if site.confirmation_status in _LOCKED_CONFIRMATION:
            result.manually_confirmed += site.confirmation_status == (
                ConfirmationStatus.MANUALLY_CONFIRMED
            )
            continue
        if only_missing and site.confirmation_status == ConfirmationStatus.AUTO_SELECTED:
            # ja tem candidata acima do limiar; so reprocessa com only_missing=False
            continue

        result.processed += 1
        _reset_candidates_for_reprocess(session, municipality.id)
        candidates: list[tuple[str, UrlSource, str | None, int | None]] = [
            (url, UrlSource.HEURISTIC, None, None)
            for url in heuristic_candidates(municipality.name)
        ]
        if provider is not None:
            query = f"prefeitura municipal de {municipality.name} piaui site oficial"
            hits = prefer_official(provider.search(query, limit=max_search_hits))
            for hit in hits:
                # escopo = homepage: reduz deep-links a raiz; descarta blocklist
                homepage = to_homepage(hit.url)
                if is_blocked(homepage):
                    continue
                candidates.append((homepage, UrlSource.SEARCH, hit.query, hit.rank))
            time.sleep(delay_s)

        best: tuple[float, UrlCandidate] | None = None
        seen: set[str] = set()
        for url, source, query, rank in candidates:
            norm = url.rstrip("/")
            if norm in seen:
                continue
            seen.add(norm)
            validation = validate_url(url, settings)
            scored = score_candidate(validation, municipality.name, source=source)
            candidate = _upsert_candidate(
                session, municipality, url, source,
                validation=validation, scored=scored,
                search_query=query, search_rank=rank,
            )
            if best is None or scored.confidence > best[0]:
                best = (scored.confidence, candidate)
            if scored.confidence >= 0.9:  # early stop: candidato muito forte
                break

        session.flush()
        outcome = _apply_best(site, best, threshold)
        result.details.append(
            {
                "municipio": municipality.name,
                "slug": municipality.slug,
                "url": site.url,
                "discovery_score": site.url_confidence,
                "validation_status": site.last_check_status.value,
                "confirmation_status": site.confirmation_status.value,
                "collection_status": site.collection_status.value,
            }
        )
        if outcome == ConfirmationStatus.AUTO_SELECTED:
            result.auto_selected += 1
        elif outcome == ConfirmationStatus.NEEDS_MANUAL_REVIEW:
            result.needs_review += 1
        else:
            result.unresolved += 1
        logger.info(
            "[%03d] %s -> %s (score=%.2f, validacao=%s, confirmacao=%s)",
            result.processed,
            municipality.name,
            site.url or "-",
            site.url_confidence or 0.0,
            site.last_check_status.value,
            site.confirmation_status.value,
        )
        if commit_each:
            session.commit()

    session.flush()
    demoted = _demote_shared_urls(session)
    if demoted:
        result.auto_selected = max(0, result.auto_selected - demoted)
        result.needs_review += demoted
        if commit_each:
            session.commit()
    return result


def _host_key(url: str | None) -> str | None:
    from urllib.parse import urlparse  # noqa: PLC0415

    host = (urlparse(url).hostname or "").lower() if url else ""
    return host.removeprefix("www.") or None


def _demote_shared_urls(session: Session) -> int:
    """Uma mesma URL nao pode ser o portal de dois municipios.

    Sites ``AUTO_SELECTED`` cujo dominio (final ou solicitado) coincide com o de
    outro municipio voltam para ``NEEDS_MANUAL_REVIEW``. Confirmacoes manuais
    nao sao alteradas. Retorna quantos sites foram rebaixados.
    """
    rows = session.execute(
        select(Municipality, MunicipalitySite).join(
            MunicipalitySite, MunicipalitySite.municipality_id == Municipality.id
        )
    ).all()
    considered = {ConfirmationStatus.AUTO_SELECTED, ConfirmationStatus.MANUALLY_CONFIRMED}
    owners: dict[str, set[int]] = {}
    for municipality, site in rows:
        if site.confirmation_status not in considered:
            continue
        for key in {_host_key(site.final_url), _host_key(site.url)} - {None}:
            owners.setdefault(key, set()).add(municipality.id)

    demoted = 0
    for municipality, site in rows:
        if site.confirmation_status != ConfirmationStatus.AUTO_SELECTED:
            continue
        keys = {_host_key(site.final_url), _host_key(site.url)} - {None}
        if any(len(owners.get(k, ())) > 1 for k in keys):
            site.confirmation_status = ConfirmationStatus.NEEDS_MANUAL_REVIEW
            site.needs_manual_review = True
            site.collection_status = CollectionStatus.URL_UNCONFIRMED
            note = "url compartilhada com outro municipio (revisar)"
            site.notes = f"{site.notes}; {note}" if site.notes else note
            demoted += 1
            logger.warning("%s: URL %s compartilhada; enviado para revisao", municipality.name,
                           site.url)
    if demoted:
        session.flush()
    return demoted


def _apply_best(
    site: MunicipalitySite, best, threshold: float
) -> ConfirmationStatus:  # noqa: ANN001
    site.last_checked_at = datetime.now(UTC)
    if best is None:
        site.confirmation_status = ConfirmationStatus.NO_URL
        site.needs_manual_review = True
        site.last_check_status = CheckStatus.UNKNOWN
        site.collection_status = CollectionStatus.PENDING
        return ConfirmationStatus.NO_URL

    confidence, candidate = best
    site.last_check_status = candidate.validation_status
    site.last_check_http_status = candidate.http_status
    site.final_url = candidate.final_url
    site.url = candidate.url  # melhor evidencia disponivel (nao == confirmada)
    site.url_source = candidate.source
    site.url_confidence = confidence

    if confidence >= threshold:
        candidate.selected = True
        candidate.status = CandidateStatus.SELECTED
        site.confirmation_status = ConfirmationStatus.AUTO_SELECTED
        site.needs_manual_review = False
        site.collection_status = CollectionStatus.EVALUABLE
        return ConfirmationStatus.AUTO_SELECTED

    site.confirmation_status = ConfirmationStatus.NEEDS_MANUAL_REVIEW
    site.needs_manual_review = True
    site.collection_status = CollectionStatus.URL_UNCONFIRMED
    return ConfirmationStatus.NEEDS_MANUAL_REVIEW


# ---------------------------------------------------------------------------
# Confirmacao / revisao manual (registrada com rastreabilidade)
# ---------------------------------------------------------------------------
def import_seed(session: Session, csv_path: str | Path) -> int:
    """Importa confirmacoes manuais. Colunas: slug|ibge_code, url, [source]."""
    path = Path(csv_path)
    applied = 0
    with path.open(encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            if (row.get("slug") or "").lstrip().startswith("#"):
                continue
            url = (row.get("url") or "").strip()
            if not url:
                continue
            municipality = _find_municipality(session, row)
            if municipality is None:
                logger.warning("seed: municipio nao encontrado para linha %r", row)
                continue
            note = (row.get("source") or "").strip() or "seed CSV"
            _confirm_manual(session, municipality, url, source=f"import-seed: {note}")
            applied += 1
    session.flush()
    logger.info("seed importado: %d URLs confirmadas manualmente de %s", applied, path)
    return applied


def set_manual_url(session: Session, slug: str, url: str, *, note: str | None = None) -> None:
    municipality = MunicipalityRepository(session).get_by_slug(slug)
    if municipality is None:
        raise ValueError(f"municipio '{slug}' nao encontrado")
    _confirm_manual(
        session, municipality, url, source=note or "confirmacao manual via CLI (discovery set-url)"
    )
    session.flush()


def reject_url(session: Session, slug: str, url: str, *, note: str | None = None) -> None:
    """Marca uma candidata como nao-oficial (rejeitada). Registrada."""
    municipality = MunicipalityRepository(session).get_by_slug(slug)
    if municipality is None:
        raise ValueError(f"municipio '{slug}' nao encontrado")
    if not url.startswith(("http://", "https://")):
        url = f"https://{url}"
    now = datetime.now(UTC)
    candidate = session.scalar(
        select(UrlCandidate).where(
            UrlCandidate.municipality_id == municipality.id, UrlCandidate.url == url
        )
    )
    if candidate is None:
        candidate = UrlCandidate(municipality_id=municipality.id, url=url, source=UrlSource.MANUAL)
        session.add(candidate)
    candidate.status = CandidateStatus.REJECTED
    candidate.selected = False
    candidate.confirmed_at = now
    candidate.reason = note or "rejeitada manualmente via CLI (discovery reject-url)"

    site = municipality.site
    if site.url and site.url.rstrip("/") == url.rstrip("/"):
        site.url = None
        site.url_confidence = None
        site.confirmation_status = ConfirmationStatus.NEEDS_MANUAL_REVIEW
        site.needs_manual_review = True
        site.collection_status = CollectionStatus.PENDING
        site.confirmation_source = candidate.reason
    session.flush()


def _find_municipality(session: Session, row: dict) -> Municipality | None:
    if row.get("ibge_code"):
        return session.scalar(
            select(Municipality).where(Municipality.ibge_code == int(row["ibge_code"]))
        )
    if row.get("slug"):
        return session.scalar(
            select(Municipality).where(Municipality.slug == row["slug"].strip())
        )
    return None


def _confirm_manual(
    session: Session, municipality: Municipality, url: str, *, source: str
) -> None:
    if not url.startswith(("http://", "https://")):
        url = f"https://{url}"
    now = datetime.now(UTC)
    site = municipality.site
    site.url = url
    site.url_source = UrlSource.MANUAL
    site.confirmation_status = ConfirmationStatus.MANUALLY_CONFIRMED
    site.confirmed_at = now
    site.confirmation_source = source
    site.needs_manual_review = False
    site.collection_status = CollectionStatus.EVALUABLE
    site.notes = source

    candidate = session.scalar(
        select(UrlCandidate).where(
            UrlCandidate.municipality_id == municipality.id, UrlCandidate.url == url
        )
    )
    if candidate is None:
        candidate = UrlCandidate(municipality_id=municipality.id, url=url, source=UrlSource.MANUAL)
        session.add(candidate)
    candidate.source = UrlSource.MANUAL
    candidate.status = CandidateStatus.MANUALLY_CONFIRMED
    candidate.selected = True
    candidate.confirmed_at = now
    candidate.reason = source


def confirm_auto_selected(
    session: Session, *, min_score: float, source: str = "confirmacao em lote (discovery_score)"
) -> list[str]:
    """Confirma em lote as URLs ``auto_selected`` com ``url_confidence >= min_score``.

    Decisao do TCC: a verificacao manual individual e reservada aos "casos
    duvidosos" (ver metodologia); candidatas com score alto (nome do municipio
    no dominio + ``.pi.gov.br`` + validacao HTTP, sem penalidades do ADR-015)
    usam a propria pontuacao, auditavel, como evidencia suficiente.

    Retorna os slugs confirmados.
    """
    stmt = (
        select(Municipality, MunicipalitySite)
        .join(MunicipalitySite, MunicipalitySite.municipality_id == Municipality.id)
        .where(
            MunicipalitySite.confirmation_status == ConfirmationStatus.AUTO_SELECTED,
            MunicipalitySite.url_confidence.is_not(None),
            MunicipalitySite.url_confidence >= min_score,
        )
    )
    confirmed: list[str] = []
    for municipality, site in session.execute(stmt).all():
        if not site.url:
            continue
        _confirm_manual(session, municipality, site.url, source=source)
        confirmed.append(municipality.slug)
    session.flush()
    logger.info(
        "confirmacao em lote: %d URLs confirmadas (score >= %.2f)", len(confirmed), min_score
    )
    return confirmed


def list_for_review(session: Session, *, include_auto_selected: bool = False) -> list[dict]:
    wanted = {ConfirmationStatus.NEEDS_MANUAL_REVIEW, ConfirmationStatus.NO_URL}
    if include_auto_selected:
        wanted.add(ConfirmationStatus.AUTO_SELECTED)
    stmt = (
        select(Municipality, MunicipalitySite)
        .join(MunicipalitySite, MunicipalitySite.municipality_id == Municipality.id)
        .where(MunicipalitySite.confirmation_status.in_(wanted))
        .order_by(Municipality.name)
    )
    return [
        {
            "slug": m.slug,
            "municipio": m.name,
            "url": s.url,
            "discovery_score": s.url_confidence,
            "validation_status": s.last_check_status.value,
            "confirmation_status": s.confirmation_status.value,
        }
        for m, s in session.execute(stmt)
    ]


def export_catalog(session: Session, path: str | Path) -> int:
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    stmt = (
        select(Municipality, MunicipalitySite)
        .join(MunicipalitySite, MunicipalitySite.municipality_id == Municipality.id)
        .order_by(Municipality.name)
    )
    rows = list(session.execute(stmt))
    with out.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow([
            "ibge_code", "slug", "municipio", "url", "url_source",
            "discovery_score", "validation_status", "confirmation_status",
            "confirmed_at", "confirmation_source", "final_url",
            "collection_status", "last_checked_at", "last_evaluated_at",
        ])
        for m, s in rows:
            writer.writerow([
                m.ibge_code, m.slug, m.name, s.url or "", s.url_source.value,
                s.url_confidence if s.url_confidence is not None else "",
                s.last_check_status.value, s.confirmation_status.value,
                s.confirmed_at.isoformat() if s.confirmed_at else "",
                s.confirmation_source or "",
                s.final_url or "", s.collection_status.value,
                s.last_checked_at.isoformat() if s.last_checked_at else "",
                s.last_evaluated_at.isoformat() if s.last_evaluated_at else "",
            ])
    logger.info("catalogo exportado: %d municipios -> %s", len(rows), out)
    return len(rows)
