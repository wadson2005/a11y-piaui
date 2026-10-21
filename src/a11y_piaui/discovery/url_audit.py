"""Triagem das URLs do catalogo para conferencia humana (ADR-021).

Nao confirma nem rejeita nada: acessa cada URL (requisicao HTTP simples),
levanta indicios de que ela pode nao ser o portal institucional do municipio
e ordena os municipios por risco. A decisao final continua humana
(``discovery set-url`` / ``discovery reject-url``).

Motivou-se pelo caso de Campinas do Piaui, cuja URL confirmada em lote era o
portal de Sao Jose do Peixe.
"""

from __future__ import annotations

import asyncio
import csv
import html
import re
from collections import defaultdict
from dataclasses import dataclass, field
from enum import IntEnum
from pathlib import Path
from urllib.parse import urlparse

from sqlalchemy import select
from sqlalchemy.orm import Session

from a11y_piaui.config import Settings, get_settings
from a11y_piaui.crawler.host_throttle import HostThrottle
from a11y_piaui.db.models import Municipality, MunicipalitySite
from a11y_piaui.discovery.candidates import ascii_fold, domain_token, short_token
from a11y_piaui.discovery.validator import UrlValidation, validate_url
from a11y_piaui.logging_conf import get_logger

logger = get_logger(__name__)


class Risk(IntEnum):
    BAIXO = 0
    MEDIO = 1
    ALTO = 2


# motivo -> nivel de risco
REASONS: dict[str, Risk] = {
    "inacessivel": Risk.ALTO,
    "http_erro": Risk.ALTO,
    "pagina_erro_ou_provisoria": Risk.ALTO,
    "titulo_cita_outro_municipio": Risk.ALTO,
    "nome_ausente_da_pagina": Risk.ALTO,
    "nome_ausente_do_titulo": Risk.MEDIO,
    "nome_ausente_do_dominio": Risk.MEDIO,
    "titulo_repetido_em_outro_municipio": Risk.MEDIO,
    "subdominio_transparencia": Risk.MEDIO,
    "sem_https": Risk.MEDIO,
    "cnpj_repetido_em_outro_municipio": Risk.BAIXO,
    "sem_cnpj_na_pagina": Risk.BAIXO,
}

_ERROR_PAGE_RE = re.compile(
    r"indispon[ií]vel|em migra[çc][ãa]o|em constru[çc][ãa]o|em manuten[çc][ãa]o|"
    r"p[áa]gina n[ãa]o encontrada|not found|unidade gestora inv[áa]lida|"
    r"site suspenso|account suspended|default web site page|it works!",
    re.IGNORECASE,
)
_CNPJ_RE = re.compile(r"\b\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}\b")
_TAG_RE = re.compile(r"<[^>]+>")


def cnpj_is_valid(cnpj: str) -> bool:
    """Valida os digitos verificadores de um CNPJ (com ou sem mascara)."""
    digits = [int(d) for d in re.sub(r"\D", "", cnpj)]
    if len(digits) != 14 or len(set(digits)) == 1:
        return False

    def check(base: list[int]) -> int:
        weights = [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2][-len(base):]
        rest = sum(d * w for d, w in zip(base, weights, strict=True)) % 11
        return 0 if rest < 2 else 11 - rest

    return check(digits[:12]) == digits[12] and check(digits[:13]) == digits[13]


def extract_cnpjs(html: str) -> list[str]:
    """CNPJs validos na pagina, em ordem de aparicao, sem repeticao."""
    seen: dict[str, None] = {}
    for match in _CNPJ_RE.findall(html or ""):
        if cnpj_is_valid(match):
            seen.setdefault(match, None)
    return list(seen)


def _norm(text: str) -> str:
    """Texto comparavel: entidades HTML decodificadas, sem acento, so [a-z0-9] e espacos.

    'S&Atilde;O PEDRO' -> 'sao pedro'; "Olho D' Agua" e "Olho D'Agua" -> 'olho d agua'.
    """
    folded = ascii_fold(html.unescape(text or ""))
    return " ".join(re.sub(r"[^a-z0-9]+", " ", folded).split())


def _name_variants(name: str) -> list[str]:
    """Formas do nome aceitas no texto: com e sem o sufixo 'do Piaui'."""
    normalized = _norm(name)
    variants = [normalized]
    stripped = re.sub(r" do piaui$", "", normalized)
    if stripped != normalized:
        variants.append(stripped)
    return variants


def _mentions(text_norm: str, name: str) -> bool:
    """``text_norm`` ja passado por ``_norm``; busca o nome como palavras inteiras."""
    padded = f" {text_norm} "
    return any(f" {v} " in padded for v in _name_variants(name))


def _name_in_host(name: str, host: str) -> bool:
    """Nome no dominio: completo, sem 'do Piaui' ou sem conectivos.

    'Lagoa do Barro do Piaui' aceita 'lagoadobarrodopiaui', 'lagoadobarro' e 'lagoabarro'.
    """
    compact = host.replace("-", "")
    tokens = {domain_token(name), short_token(name)}
    tokens.update(v.replace(" ", "") for v in _name_variants(name))
    return any(token in compact for token in tokens)


def _other_municipality_in(
    title_norm: str, name: str, other_names: list[str], *, own_in_title: bool
) -> str | None:
    """Outro municipio citado no titulo, se houver.

    Se o proprio nome aparece no titulo, so conta um nome mais longo que o
    contenha (ex.: 'Cocal dos Alves' no portal de 'Cocal'). Se nao aparece,
    ignora nomes contidos no proprio nome (ex.: 'Cocal' no de 'Cocal de Telha').
    """
    own_norm = _norm(name)
    for other in sorted(other_names, key=len, reverse=True):
        contains_own = _mentions(_norm(other), name)
        if own_in_title and not contains_own:
            continue
        if not own_in_title and _mentions(own_norm, other):
            continue
        if _mentions(title_norm, other):
            return other
    return None


@dataclass(slots=True)
class UrlAuditRow:
    slug: str
    name: str
    url: str | None
    confirmation_source: str | None
    final_url: str | None = None
    http_status: int | None = None
    title: str | None = None
    cnpjs: list[str] = field(default_factory=list)
    other_municipality_in_title: str | None = None
    title_shared_with: list[str] = field(default_factory=list)
    cnpj_shared_with: list[str] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)
    error: str | None = None

    @property
    def risk(self) -> Risk:
        return max((REASONS[r] for r in self.reasons), default=Risk.BAIXO)


def assess(
    slug: str,
    name: str,
    url: str | None,
    confirmation_source: str | None,
    validation: UrlValidation | None,
    other_names: list[str],
) -> UrlAuditRow:
    """Indicios sobre UMA url, sem considerar os demais municipios."""
    row = UrlAuditRow(slug=slug, name=name, url=url, confirmation_source=confirmation_source)
    if validation is None or not validation.reachable or validation.html is None:
        row.reasons.append("inacessivel")
        if validation is not None:
            row.http_status = validation.http_status
            row.final_url = validation.final_url
            row.error = validation.error or validation.status.value
        return row

    row.final_url = validation.final_url
    row.http_status = validation.http_status
    row.title = html.unescape(validation.page_title) if validation.page_title else None
    row.cnpjs = extract_cnpjs(validation.html)
    if validation.http_status is not None and validation.http_status >= 400:
        row.reasons.append("http_erro")

    title_norm = _norm(row.title or "")
    text_norm = _norm(_TAG_RE.sub(" ", validation.html))
    host = (urlparse(row.final_url or url or "").hostname or "").lower()

    if _ERROR_PAGE_RE.search(row.title or ""):
        row.reasons.append("pagina_erro_ou_provisoria")
    if not _mentions(text_norm, name):
        row.reasons.append("nome_ausente_da_pagina")
    own_in_title = _mentions(title_norm, name)
    if not own_in_title:
        row.reasons.append("nome_ausente_do_titulo")
    other = _other_municipality_in(title_norm, name, other_names, own_in_title=own_in_title)
    if other:
        row.other_municipality_in_title = other
        row.reasons.append("titulo_cita_outro_municipio")
    if not _name_in_host(name, host):
        row.reasons.append("nome_ausente_do_dominio")
    if host.startswith("transparencia."):
        row.reasons.append("subdominio_transparencia")
    if (row.final_url or "").startswith("http://"):
        row.reasons.append("sem_https")
    if not row.cnpjs:
        row.reasons.append("sem_cnpj_na_pagina")
    return row


def flag_duplicates(rows: list[UrlAuditRow]) -> None:
    """Marca titulos e CNPJs que aparecem em paginas de mais de um municipio.

    CNPJ repetido tem risco baixo: costuma ser o da empresa que desenvolve os
    portais. Titulo repetido so e marcado se nao contiver o nome do municipio.
    """
    by_title: dict[str, list[UrlAuditRow]] = defaultdict(list)
    by_cnpj: dict[str, list[UrlAuditRow]] = defaultdict(list)
    for row in rows:
        if row.title and "nome_ausente_do_titulo" in row.reasons:
            by_title[_norm(row.title)].append(row)
        for cnpj in row.cnpjs:
            by_cnpj[cnpj].append(row)

    for group in by_title.values():
        if len(group) > 1:
            for row in group:
                row.title_shared_with = sorted(r.slug for r in group if r is not row)
                row.reasons.append("titulo_repetido_em_outro_municipio")
    for group in by_cnpj.values():
        if len(group) > 1:
            for row in group:
                others = {r.slug for r in group if r is not row}
                row.cnpj_shared_with = sorted(set(row.cnpj_shared_with) | others)
                if "cnpj_repetido_em_outro_municipio" not in row.reasons:
                    row.reasons.append("cnpj_repetido_em_outro_municipio")


async def _fetch_all(
    targets: list[tuple[str, str]], settings: Settings, host_interval_s: float, concurrency: int
) -> dict[str, UrlValidation]:
    """Valida as URLs respeitando o intervalo por servidor (HostThrottle)."""
    throttle = HostThrottle(host_interval_s)
    semaphore = asyncio.Semaphore(concurrency)
    results: dict[str, UrlValidation] = {}

    async def one(slug: str, url: str) -> None:
        async with throttle.slot(url), semaphore:
            results[slug] = await asyncio.to_thread(validate_url, url, settings)
            logger.info("auditoria: %s -> %s", slug, results[slug].status.value)

    await asyncio.gather(*(one(slug, url) for slug, url in targets))
    return results


def audit_catalog(
    session: Session,
    *,
    host_interval_s: float = 10.0,
    concurrency: int = 4,
    settings: Settings | None = None,
) -> list[UrlAuditRow]:
    """Audita a URL atual de cada municipio. Retorna as linhas ordenadas por risco."""
    settings = settings or get_settings()
    rows_db = session.execute(
        select(Municipality.slug, Municipality.name, MunicipalitySite.url,
               MunicipalitySite.confirmation_source)
        .join(MunicipalitySite, MunicipalitySite.municipality_id == Municipality.id)
        .order_by(Municipality.name)
    ).all()
    targets = [(slug, url) for slug, _name, url, _src in rows_db if url]
    validations = asyncio.run(_fetch_all(targets, settings, host_interval_s, concurrency))

    names = [name for _slug, name, _url, _src in rows_db]
    rows = [
        assess(slug, name, url, src, validations.get(slug), [n for n in names if n != name])
        for slug, name, url, src in rows_db
    ]
    flag_duplicates(rows)
    rows.sort(key=lambda r: (-r.risk, -len(r.reasons), r.name))
    return rows


CSV_COLUMNS = [
    "risco", "motivos", "slug", "municipio", "url", "url_final", "http", "titulo",
    "outro_municipio_no_titulo", "titulo_igual_a", "cnpjs", "cnpj_igual_a",
    "fonte_da_confirmacao", "erro_de_acesso", "conferido", "decisao", "observacao",
]


def write_csv(rows: list[UrlAuditRow], out_path: Path) -> Path:
    """CSV para conferencia humana; as 3 ultimas colunas ficam em branco."""
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.writer(fh, delimiter=";")
        writer.writerow(CSV_COLUMNS)
        for r in rows:
            writer.writerow([
                r.risk.name, ", ".join(r.reasons), r.slug, r.name, r.url or "",
                r.final_url or "", r.http_status or "", r.title or "",
                r.other_municipality_in_title or "", ", ".join(r.title_shared_with),
                ", ".join(r.cnpjs), ", ".join(r.cnpj_shared_with),
                r.confirmation_source or "", (r.error or "")[:200], "", "", "",
            ])
    return out_path
