"""URLs por endereco IP na coleta de referencia (secao 5.4 do artigo).

A ferramenta agrupa as URLs pelo primeiro endereco IPv4 que ``getaddrinfo``
devolve para o host (``crawler/host_throttle.py``) e serializa os acessos de
cada grupo. Todas as tarefas entram na fila no inicio da execucao, entao cada
URL do grupo, exceto a primeira, registra no log uma espera
("aguardando ... antes do proximo acesso a <IP>"). Logo, URLs por IP = esperas + 1,
para os IPs com duas ou mais URLs. As novas tentativas de navegacao acontecem
dentro da mesma vaga e nao geram espera extra.

O que a contagem mostra: quantas das 224 URLs acessadas na execucao 9
resolviam para o mesmo IP. Nao identifica servidor fisico, provedor nem
fornecedor (um IP pode ser hospedagem compartilhada, proxy reverso ou CDN), e
cobre as 224 URLs da execucao, nao apenas os 222 portais analisados.

O log usa a hora local de Teresina (UTC-3); a janela vem de ``evaluation_runs``
e o script confere o deslocamento pela linha de encerramento da execucao.
"""

from __future__ import annotations

import argparse
import os
import re
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path

from comum import EXECUCAO_REFERENCIA, SAIDAS, SAIDAS_PRIVADAS, Saida, abrir_banco
from sqlalchemy import select

from a11y_piaui.db.models import EvaluationRun

FUSO_DO_LOG = timedelta(hours=-3)
_LINHA = re.compile(r"^\[\w+\] (\d{4}-\d\d-\d\d \d\d:\d\d:\d\d),\d+ (.*)$")
_ESPERA = re.compile(r"aguardando \d+s antes do proximo acesso a (\S+)")


def ler_log(caminho: Path):
    with caminho.open(encoding="utf-8", errors="replace") as fh:
        for linha in fh:
            m = _LINHA.match(linha)
            if m:
                yield datetime.strptime(m.group(1), "%Y-%m-%d %H:%M:%S"), m.group(2)


def contar_por_ip(session, log: Path) -> tuple[EvaluationRun, list[tuple[int, str]]]:
    """(execucao, [(URLs, IP), ...]) para os IPs com duas ou mais URLs, do maior para o menor."""
    run = session.scalars(
        select(EvaluationRun).where(EvaluationRun.id == EXECUCAO_REFERENCIA)
    ).one()
    inicio = run.started_at + FUSO_DO_LOG
    fim = run.finished_at + FUSO_DO_LOG
    esperas: Counter[str] = Counter()
    encerramentos = []
    for quando, texto in ler_log(log):
        if not inicio <= quando <= fim + timedelta(minutes=1):
            continue
        if m := _ESPERA.search(texto):
            esperas[m.group(1)] += 1
        if f"execucao {EXECUCAO_REFERENCIA} encerrada" in texto:
            encerramentos.append(quando)
    if not encerramentos or abs(max(encerramentos) - fim) > timedelta(minutes=2):
        raise SystemExit(
            "o encerramento da execucao no log nao confere com o banco; "
            "verifique o fuso horario do log"
        )
    return run, sorted(((n + 1, ip) for ip, n in esperas.items()), reverse=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--banco", default=os.environ.get("A11Y_BANCO_CONGELADO"))
    parser.add_argument("--log", required=True, help="logs/a11y_piaui.log da coleta")
    args = parser.parse_args()
    if not args.banco:
        parser.error("informe --banco")

    session = abrir_banco(args.banco)
    run, por_ip = contar_por_ip(session, Path(args.log))
    total = run.total_targets
    inicio, fim = run.started_at + FUSO_DO_LOG, run.finished_at + FUSO_DO_LOG
    out = Saida(SAIDAS / "enderecos_ip.txt")
    priv = Saida(SAIDAS_PRIVADAS / "enderecos_ip_mapeamento.txt", eco=False)
    priv("PRIVADO - nao versionar. Rotulo -> endereco IP.")
    out(
        f"Execucao {EXECUCAO_REFERENCIA}: {total} URLs acessadas; janela do log "
        f"{inicio:%d/%m %H:%M} a {fim:%d/%m %H:%M} (hora local)"
    )
    out(f"IPs com duas ou mais URLs: {len(por_ip)}; URLs nesses IPs: {sum(n for n, _ in por_ip)}")
    for i, (n, ip) in enumerate(por_ip, start=1):
        out(f"IP-{i}: {n} URLs")
        priv(f"IP-{i}: {ip}")
    oito = sum(n for n, _ in por_ip[:8])
    out(f"Oito IPs mais frequentes: {oito} URLs ({100 * oito / total:.1f}% de {total})")
    out.fechar()
    priv.fechar()


if __name__ == "__main__":
    main()
