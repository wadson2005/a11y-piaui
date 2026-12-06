"""Integração real: Playwright + Chromium + axe-core + banco + relatório.

Avalia uma página HTML local (``tests/fixtures/auditoria_local``) servida em
127.0.0.1; nenhum portal e acessado. E pulado se o Chromium do Playwright não
estiver instalado (``python -m playwright install chromium``).
"""

from __future__ import annotations

import csv
import functools
import socket
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from typer.testing import CliRunner

from a11y_piaui.cli.main import app

PAGINA = Path(__file__).parent / "fixtures" / "auditoria_local"
ESPERADAS = {"html-has-lang", "color-contrast", "image-alt", "link-name", "button-name", "label"}


def _chromium_disponivel() -> bool:
    try:
        from playwright.sync_api import sync_playwright

        with sync_playwright() as p:
            p.chromium.launch().close()
        return True
    except Exception:
        return False


pytestmark = pytest.mark.skipif(
    not _chromium_disponivel(), reason="Chromium do Playwright nao instalado"
)


class _Silencioso(SimpleHTTPRequestHandler):
    def log_message(self, *args) -> None:  # noqa: D102
        pass


def _servidor(porta: int = 0) -> ThreadingHTTPServer:
    handler = functools.partial(_Silencioso, directory=str(PAGINA))
    srv = ThreadingHTTPServer(("127.0.0.1", porta), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def _porta_livre() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_auditoria_real_de_pagina_local(tmp_path, monkeypatch):
    monkeypatch.setenv("A11Y_AUDITORIAS", str(tmp_path / "auditorias"))
    monkeypatch.setenv("NAV_RETRIES", "0")
    um = _servidor()
    porta_dois = _porta_livre()  # sem servidor na 1a execução: falha e vai para a repescagem
    referencia = tmp_path / "referencia.csv"
    referencia.write_text(
        "ibge_code,municipio,slug,microrregiao,mesorregiao,url_referencia\n"
        f"9900001,Teste Um,teste-um,M,Meso,http://127.0.0.1:{um.server_port}/\n"
        f"9900002,Teste Dois,teste-dois,M,Meso,http://127.0.0.1:{porta_dois}/\n",
        encoding="utf-8",
    )
    runner = CliRunner()
    dois = None
    try:
        r = runner.invoke(app, ["auditoria", "iniciar", "local", "--referencia", str(referencia)])
        assert r.exit_code == 0, r.output
        r = runner.invoke(app, ["auditoria", "executar", "local"])
        assert r.exit_code == 0, r.output
        dois = _servidor(porta_dois)
        r = runner.invoke(app, ["auditoria", "repescar", "local"])
        assert r.exit_code == 0, r.output
        r = runner.invoke(app, ["auditoria", "relatorio", "local"])
        assert r.exit_code == 0, r.output
    finally:
        um.shutdown()
        if dois:
            dois.shutdown()

    destino = tmp_path / "auditorias" / "local" / "resultados" / "execucao_1"
    avaliacoes = list(csv.DictReader((destino / "run_1_evaluations.csv").open(encoding="utf-8")))
    assert [a["status"] for a in avaliacoes] == ["success", "success"]  # repescagem incluida
    regras = csv.DictReader((destino / "run_1_rules.csv").open(encoding="utf-8"))
    violadas = {(r["ibge_code"], r["rule_id"]) for r in regras if r["result_group"] == "violations"}
    assert {regra for _, regra in violadas} == ESPERADAS
    assert {cod for cod, _ in violadas} == {"9900001", "9900002"}
    assert (destino / "painel.html").is_file()
    assert len(list((destino / "figuras").glob("*.png"))) == 5
