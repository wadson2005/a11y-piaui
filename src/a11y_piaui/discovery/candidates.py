"""Geracao de URLs candidatas por heuristica de dominio.

Padroes comuns de portais municipais no Brasil (UF PI). Nenhuma URL e
"inventada" como oficial: sao apenas hipoteses a serem validadas (validator.py)
e pontuadas (service.py). Sem validacao positiva, nada e promovido ao catalogo.
"""

from __future__ import annotations

import unicodedata

from a11y_piaui.enums import UrlSource


def domain_token(name: str) -> str:
    """'Olho D'Agua do Piaui' -> 'olhodaguadopiaui' (sem acento, so alfanumerico)."""
    normalized = unicodedata.normalize("NFKD", name)
    ascii_name = normalized.encode("ascii", "ignore").decode("ascii").lower()
    return "".join(ch for ch in ascii_name if ch.isalnum())


def short_token(name: str) -> str:
    """Remove conectivos ('sao joao do piaui' -> 'saojoao')."""
    normalized = unicodedata.normalize("NFKD", name)
    ascii_name = normalized.encode("ascii", "ignore").decode("ascii").lower()
    stop = {"de", "do", "da", "dos", "das", "e"}
    words = [w for w in ascii_name.replace("'", " ").split() if w and w not in stop]
    # remove sufixo geografico redundante ('piaui') quando ha mais de uma palavra
    if len(words) > 1 and words[-1] == "piaui":
        words = words[:-1]
    return "".join(words)


def heuristic_candidates(name: str) -> list[str]:
    """URLs candidatas ordenadas por probabilidade a priori."""
    full = domain_token(name)
    short = short_token(name)
    hosts: list[str] = []

    def add(host: str) -> None:
        if host not in hosts:
            hosts.append(host)

    for token in dict.fromkeys([full, short]):
        if not token:
            continue
        add(f"{token}.pi.gov.br")
        add(f"www.{token}.pi.gov.br")
        add(f"{token}pi.pi.gov.br")
        add(f"pm{token}.pi.gov.br")
        add(f"prefeitura{token}.pi.gov.br")
        add(f"{token}.pi.gov.br".replace(".pi.gov.br", ".gov.br"))

    return [f"https://{h}" for h in hosts]


def candidates_with_source(name: str) -> list[tuple[str, UrlSource]]:
    return [(url, UrlSource.HEURISTIC) for url in heuristic_candidates(name)]
