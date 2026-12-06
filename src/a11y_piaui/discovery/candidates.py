"""Geração de URLs candidatas por heurística de domínio.

Padrões comuns de portais municipais no Brasil (UF PI). Nenhuma URL e
"inventada" como oficial: são apenas hipoteses a serem validadas (validator.py)
e pontuadas (service.py). Sem validação positiva, nada e promovido ao catalogo.
"""

from __future__ import annotations

import unicodedata


def ascii_fold(name: str) -> str:
    """Remove acentuação e normaliza para minusculas ASCII.

    Base comum a domain_token/short_token aqui e a slugify em discovery/ibge.py
    (extraido para não duplicar a mesma normalização NFKD em tres lugares).
    """
    normalized = unicodedata.normalize("NFKD", name)
    return normalized.encode("ascii", "ignore").decode("ascii").lower()


def domain_token(name: str) -> str:
    """'Olho D'Agua do Piaui' -> 'olhodaguadopiaui' (sem acento, só alfanumérico)."""
    return "".join(ch for ch in ascii_fold(name) if ch.isalnum())


def short_token(name: str) -> str:
    """Remove conectivos ('sao joão do piaui' -> 'saojoao')."""
    ascii_name = ascii_fold(name)
    stop = {"de", "do", "da", "dos", "das", "e"}
    words = [w for w in ascii_name.replace("'", " ").split() if w and w not in stop]
    # remove sufixo geográfico redundante ('piaui') quando há mais de uma palavra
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
        # Padrão de domínio com sufixo UF redundante (ex.: teresinapi.pi.gov.br).
        # Só faz sentido quando o token NÃO já termina em "piaui" (domain_token
        # mantem esse sufixo): aplicar aqui geraria "...piauipi.pi.gov.br".
        if not token.endswith("piaui"):
            add(f"{token}pi.pi.gov.br")
        add(f"pm{token}.pi.gov.br")
        add(f"prefeitura{token}.pi.gov.br")
        add(f"{token}.pi.gov.br".replace(".pi.gov.br", ".gov.br"))

    return [f"https://{h}" for h in hosts]

