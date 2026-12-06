"""Fonte oficial de municípios: API de localidades do IBGE (UF 22 = Piauí).

Documentação: https://servicodados.ibge.gov.br/api/docs/localidades
"""

from __future__ import annotations

from dataclasses import dataclass

import httpx

from a11y_piaui.config import Settings, get_settings
from a11y_piaui.discovery.candidates import ascii_fold
from a11y_piaui.logging_conf import get_logger

logger = get_logger(__name__)


@dataclass(slots=True)
class IbgeMunicipality:
    ibge_code: int
    name: str
    slug: str
    microregion: str | None
    mesoregion: str | None


def slugify(name: str) -> str:
    """'Sao João do Piaui' -> 'sao-joao-do-piaui' (ASCII, minusculo, hifens)."""
    ascii_name = ascii_fold(name)
    out = []
    for ch in ascii_name:
        if ch.isalnum():
            out.append(ch)
        elif ch in " -_/'":
            out.append(" ")
    return "-".join("".join(out).split())


def _parse(entry: dict) -> IbgeMunicipality:
    micro = entry.get("microrregiao") or {}
    meso = micro.get("mesorregiao") or {}
    return IbgeMunicipality(
        ibge_code=int(entry["id"]),
        name=entry["nome"],
        slug=slugify(entry["nome"]),
        microregion=micro.get("nome"),
        mesoregion=meso.get("nome"),
    )


def fetch_piaui_municipalities(settings: Settings | None = None) -> list[IbgeMunicipality]:
    settings = settings or get_settings()
    logger.info("consultando IBGE: %s", settings.ibge_municipios_url)
    resp = httpx.get(settings.ibge_municipios_url, timeout=30.0, follow_redirects=True)
    resp.raise_for_status()
    data = resp.json()
    municipalities = [_parse(item) for item in data]
    logger.info("IBGE retornou %d municipios do Piaui", len(municipalities))
    return municipalities
