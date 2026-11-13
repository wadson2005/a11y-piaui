"""Creditos de desenvolvedor no HTML registrado pela ferramenta (secao 5.4 do artigo).

Procura, em cada elemento registrado pelo axe-core, o texto que segue
"desenvolvido por". O HTML guardado cobre apenas os elementos avaliados, entao a
contagem e um limite inferior. A busca e feita elemento a elemento: concatenar o
HTML de elementos diferentes gerava um falso positivo (texto de noticia).

Os fornecedores aparecem como rotulos (Fornecedor A, B, ...), atribuidos por
numero de paginas (decrescente); no empate, empresa antes de endereco de e-mail.
O nome correspondente a cada rotulo so e gravado em ``saidas/privado/``.
"""

from __future__ import annotations

import hashlib
import re
import string
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass

from comum import (
    EXECUCAO_REFERENCIA,
    SAIDAS,
    SAIDAS_PRIVADAS,
    Saida,
    abrir_banco,
    argumentos,
    avaliacoes_analisadas,
    html_dos_nos,
    municipio_por_avaliacao,
    payloads,
    violacoes,
)

_CREDITO = re.compile(r"desenvolvid[oa]\s+por\s*:?\s*(?:<[^>]+>\s*)*([^<]{2,80})", re.IGNORECASE)


def _chave(texto: str) -> str:
    """Tres primeiras palavras, sem acento e em minusculas (agrupa variacoes)."""
    ascii_ = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode().lower()
    return " ".join(re.findall(r"[a-z0-9@]+", ascii_)[:3])


@dataclass
class Fornecedor:
    rotulo: str
    chave: str
    exemplo: str
    avaliacoes: set[int]

    @property
    def e_email(self) -> bool:
        return "@" in self.chave


def fornecedores(session, ids: list[int]) -> list[Fornecedor]:
    """Agrupa as avaliacoes pelo credito encontrado e atribui os rotulos."""
    grupos: dict[str, set[int]] = defaultdict(set)
    exemplos: dict[str, str] = {}
    for ev_id, payload in payloads(session, ids):
        for html in html_dos_nos(payload):
            for m in _CREDITO.finditer(html):
                chave = _chave(m.group(1))
                if chave:
                    grupos[chave].add(ev_id)
                    exemplos.setdefault(chave, m.group(1).strip())

    def ordem(chave: str) -> tuple:
        return (-len(grupos[chave]), "@" in chave, hashlib.sha256(chave.encode()).hexdigest())

    letras = iter(string.ascii_uppercase)
    return [
        Fornecedor(next(letras), chave, exemplos[chave], grupos[chave])
        for chave in sorted(grupos, key=ordem)
    ]


def main() -> None:
    args = argumentos(__doc__.splitlines()[0])
    session = abrir_banco(args.banco)
    ids = avaliacoes_analisadas(session, EXECUCAO_REFERENCIA)
    lista = fornecedores(session, ids)

    combinacao: dict[int, frozenset[str]] = defaultdict(frozenset)
    for r in violacoes(session, ids):
        combinacao[r.site_evaluation_id] = combinacao[r.site_evaluation_id] | {r.rule_id}

    out = Saida(SAIDAS / "creditos.txt")
    com_credito = set().union(*(f.avaliacoes for f in lista)) if lista else set()
    out(f"Portais analisados: {len(ids)}")
    out(f"Paginas com credito de desenvolvedor: {len(com_credito)}")
    out("Rotulo | tipo | paginas | combinacoes distintas de regras violadas | maior grupo")
    for f in lista:
        combos = Counter(combinacao[e] for e in f.avaliacoes)
        tipo = "e-mail" if f.e_email else "empresa"
        out(
            f"Fornecedor {f.rotulo} | {tipo} | {len(f.avaliacoes)} | {len(combos)} | "
            f"{combos.most_common(1)[0][1]}"
        )
    out.fechar()

    nomes = municipio_por_avaliacao(session, ids)
    priv = Saida(SAIDAS_PRIVADAS / "creditos_mapeamento.txt", eco=False)
    priv("PRIVADO - nao versionar. Rotulo -> texto do credito e municipios.")
    for f in lista:
        municipios = ", ".join(sorted(nomes[e].name for e in f.avaliacoes))
        priv(f"Fornecedor {f.rotulo}: {f.exemplo!r} | {municipios}")
    priv.fechar()


if __name__ == "__main__":
    main()
