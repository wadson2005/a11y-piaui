"""axe-core conferido antes do uso, banco ancorado no projeto e fluxo de nova auditoria."""

from __future__ import annotations

import csv
import hashlib

import pytest
from sqlalchemy import func, select
from typer.testing import CliRunner

from a11y_piaui import config as cfg
from a11y_piaui.accessibility.axe_runner import AxeSource, AxeSourceError
from a11y_piaui.accessibility.normalizer import normalize_axe_payload
from a11y_piaui.cli.main import app
from a11y_piaui.dto import EvaluationOutcome
from a11y_piaui.enums import SiteEvaluationStatus

runner = CliRunner()


# --- axe-core ---------------------------------------------------------------
def _vendor(tmp_path, conteudo: bytes, *, registrar: bool = True):
    pasta = tmp_path / "axe"
    pasta.mkdir()
    (pasta / "axe.min.js").write_bytes(conteudo)
    if registrar:
        digest = hashlib.sha256(conteudo).hexdigest()
        (pasta / "SHA256").write_text(f"{digest}  axe.min.js\n", encoding="utf-8")
    return pasta / "axe.min.js"


def _settings_com_axe(monkeypatch, caminho):
    monkeypatch.setenv("AXE_JS_PATH", str(caminho))
    cfg.get_settings.cache_clear()
    return cfg.get_settings()


def test_axe_vendorizado_confere():
    source = AxeSource().load()
    assert 'axe.version="4.10.2"' in source


def test_axe_ausente_nao_e_baixado(tmp_path, monkeypatch):
    settings = _settings_com_axe(monkeypatch, tmp_path / "nao_existe" / "axe.min.js")
    with pytest.raises(AxeSourceError, match="fetch_axe_core"):
        AxeSource(settings).load()
    assert not (tmp_path / "nao_existe").exists()


def test_axe_de_outra_versao_e_recusado(tmp_path, monkeypatch):
    caminho = _vendor(tmp_path, b'/*! axe */ axe.version="4.11.0";')
    with pytest.raises(AxeSourceError, match="4.10.2"):
        AxeSource(_settings_com_axe(monkeypatch, caminho)).load()


def test_axe_alterado_e_recusado(tmp_path, monkeypatch):
    caminho = _vendor(tmp_path, b'axe.version="4.10.2";')
    caminho.write_bytes(b'axe.version="4.10.2"; /* alterado */')
    with pytest.raises(AxeSourceError, match="SHA-256"):
        AxeSource(_settings_com_axe(monkeypatch, caminho)).load()


def test_axe_sem_registro_de_hash_e_recusado(tmp_path, monkeypatch):
    caminho = _vendor(tmp_path, b'axe.version="4.10.2";', registrar=False)
    with pytest.raises(AxeSourceError, match="SHA256"):
        AxeSource(_settings_com_axe(monkeypatch, caminho)).load()


# --- caminho do banco --------------------------------------------------------
def test_banco_relativo_e_resolvido_a_partir_do_projeto(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("DATABASE_URL", "sqlite:///a11y_piaui.db")
    cfg.get_settings.cache_clear()
    esperado = (cfg.PROJECT_ROOT / "a11y_piaui.db").as_posix()
    assert cfg.get_settings().database_url == f"sqlite:///{esperado}"


def test_banco_absoluto_nao_muda(tmp_path, monkeypatch):
    url = f"sqlite:///{(tmp_path / 'x.db').as_posix()}"
    monkeypatch.setenv("DATABASE_URL", url)
    cfg.get_settings.cache_clear()
    assert cfg.get_settings().database_url == url


def test_opcao_banco_da_cli(tmp_path):
    banco = tmp_path / "outro" / "teste.db"
    banco.parent.mkdir()
    result = runner.invoke(app, ["--banco", str(banco), "db", "upgrade"])
    assert result.exit_code == 0, result.output
    assert banco.is_file()


# --- nova auditoria com dados simulados ----------------------------------------
class _AvaliadorSimulado:
    """Nenhum acesso a rede: 'picos' falha, os demais recebem o payload de exemplo."""

    def __init__(self, payload: dict) -> None:
        self.payload = payload

    async def evaluate(self, target) -> EvaluationOutcome:  # noqa: ANN001
        if target.slug == "picos":
            return EvaluationOutcome(
                target=target,
                status=SiteEvaluationStatus.TIMEOUT,
                requested_url=target.url,
                error_type="timeout",
                error_message="simulado",
            )
        return EvaluationOutcome(
            target=target,
            status=SiteEvaluationStatus.SUCCESS,
            requested_url=target.url,
            final_url=target.url,
            http_status=200,
            duration_ms=5,
            raw_payload=self.payload,
            normalized=normalize_axe_payload(self.payload),
            axe_version="4.10.2",
        )


@pytest.fixture
def referencia(tmp_path):
    caminho = tmp_path / "referencia.csv"
    linhas = [
        (
            "2211001",
            "Teresina",
            "teresina",
            "Teresina",
            "Centro-Norte Piauiense",
            "https://pmt.pi.gov.br",
        ),
        (
            "2207702",
            "Parnaíba",
            "parnaiba",
            "Litoral Piauiense",
            "Norte Piauiense",
            "https://parnaiba.pi.gov.br",
        ),
        ("2208007", "Picos", "picos", "Picos", "Sudeste Piauiense", "https://picos.pi.gov.br"),
    ]
    with caminho.open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(
            ["ibge_code", "municipio", "slug", "microrregiao", "mesorregiao", "url_referencia"]
        )
        w.writerows(linhas)
    return caminho


def test_fluxo_de_nova_auditoria(tmp_path, monkeypatch, referencia, axe_payload):
    from a11y_piaui.evaluation import service

    monkeypatch.setenv("A11Y_AUDITORIAS", str(tmp_path / "auditorias"))
    simulado = _AvaliadorSimulado(axe_payload)
    original = service.EvaluationService
    monkeypatch.setattr(
        service, "EvaluationService", lambda *a, **k: original(*a, evaluator=simulado, **k)
    )

    r = runner.invoke(app, ["auditoria", "iniciar", "teste", "--referencia", str(referencia)])
    assert r.exit_code == 0, r.output
    banco = tmp_path / "auditorias" / "teste" / "a11y_piaui.db"
    assert banco.is_file()

    r = runner.invoke(app, ["auditoria", "iniciar", "teste", "--referencia", str(referencia)])
    assert r.exit_code == 1  # nao sobrescreve

    r = runner.invoke(app, ["auditoria", "executar", "teste"])
    assert r.exit_code == 0, r.output
    r = runner.invoke(app, ["auditoria", "repescar", "teste"])
    assert r.exit_code == 0, r.output
    r = runner.invoke(app, ["auditoria", "relatorio", "teste"])
    assert r.exit_code == 0, r.output

    destino = tmp_path / "auditorias" / "teste" / "resultados" / "execucao_1"
    assert (destino / "painel.html").is_file()
    assert len(list((destino / "figuras").glob("*.png"))) == 5
    avaliacoes = next(destino.glob("run_1_evaluations.csv"))
    linhas = list(csv.DictReader(avaliacoes.open(encoding="utf-8")))
    assert {row["status"] for row in linhas} == {"success", "timeout"}
    assert len(linhas) == 3  # uma linha por municipio, repescagem incluida

    from a11y_piaui.db.base import session_scope
    from a11y_piaui.db.models import EvaluationRun, MunicipalitySite

    with session_scope() as session:
        assert session.scalar(select(func.count(EvaluationRun.id))) == 2  # execucao + repescagem
        fontes = set(session.scalars(select(MunicipalitySite.confirmation_source)))
    assert fontes == {"lista de referencia (referencia.csv)"}


def test_auditoria_inexistente(tmp_path, monkeypatch):
    monkeypatch.setenv("A11Y_AUDITORIAS", str(tmp_path))
    r = runner.invoke(app, ["auditoria", "relatorio", "nao-existe"])
    assert r.exit_code == 1
