"""Fixtures compartilhadas. Nenhum teste depende de rede ou navegador."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

import pytest

# Antes de importar o pacote: os modulos configuram o log na importacao, e os
# testes nao devem escrever no log da pesquisa (logs/ do projeto).
os.environ.setdefault("LOG_DIR", tempfile.mkdtemp(prefix="a11y_piaui_testes_"))

from a11y_piaui import config as cfg  # noqa: E402
from a11y_piaui import logging_conf  # noqa: E402
from a11y_piaui.db import base as db_base  # noqa: E402
from a11y_piaui.db.base import Base  # noqa: E402

FIXTURES = Path(__file__).parent / "fixtures"
_CACHED = (cfg.get_settings, db_base.get_engine, db_base._session_factory)


def _clear_caches() -> None:
    for fn in _CACHED:
        fn.cache_clear()


@pytest.fixture(autouse=True)
def _isolated_env(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'test.db'}")
    monkeypatch.setenv("LOG_DIR", str(tmp_path / "logs"))
    monkeypatch.setenv("RAW_DIR", str(tmp_path / "raw"))
    monkeypatch.setenv("DISCOVERY_SEARCH_PROVIDER", "none")
    monkeypatch.setenv("DISCOVERY_REQUEST_DELAY_MS", "0")
    monkeypatch.setenv("SETTLE_MS", "0")
    monkeypatch.setenv("HOST_MIN_INTERVAL_S", "0")
    monkeypatch.setenv("LOG_LEVEL", "WARNING")
    _clear_caches()
    logging_conf._CONFIGURED = False
    yield
    _clear_caches()


@pytest.fixture
def settings():
    return cfg.get_settings()


@pytest.fixture
def session(settings):
    from a11y_piaui.db import models  # noqa: F401 - registra tabelas
    from a11y_piaui.db.base import get_engine, new_session
    from a11y_piaui.db.seed import seed_wcag_criteria

    Base.metadata.create_all(get_engine())
    sess = new_session()
    seed_wcag_criteria(sess)
    sess.commit()
    try:
        yield sess
    finally:
        sess.close()


@pytest.fixture
def axe_payload() -> dict:
    return json.loads((FIXTURES / "axe_result_sample.json").read_text(encoding="utf-8"))


@pytest.fixture
def outcome_factory(settings):
    """Cria um EvaluationOutcome normalizado a partir de um payload do axe."""
    from datetime import UTC, datetime

    from a11y_piaui.accessibility.normalizer import normalize_axe_payload
    from a11y_piaui.dto import EvaluationOutcome, EvaluationTarget
    from a11y_piaui.enums import SiteEvaluationStatus

    def _factory(
        municipality,
        payload: dict | None,
        *,
        status: SiteEvaluationStatus = SiteEvaluationStatus.SUCCESS,
        url: str = "https://exemplo.pi.gov.br/",
        error_type: str | None = None,
    ) -> EvaluationOutcome:
        target = EvaluationTarget(
            municipality_id=municipality.id,
            ibge_code=municipality.ibge_code,
            name=municipality.name,
            slug=municipality.slug,
            url=url,
        )
        normalized = normalize_axe_payload(payload) if payload is not None else None
        now = datetime.now(UTC)
        return EvaluationOutcome(
            target=target,
            status=status,
            requested_url=url,
            final_url=url,
            http_status=200 if payload is not None else None,
            started_at=now,
            finished_at=now,
            duration_ms=1234,
            attempts=1,
            error_type=error_type,
            page_title="Exemplo",
            axe_version="4.10.2",
            raw_payload=payload,
            normalized=normalized,
        )

    return _factory


@pytest.fixture
def make_municipality(session):
    from a11y_piaui.discovery.ibge import slugify
    from a11y_piaui.persistence.repositories import MunicipalityRepository

    repo = MunicipalityRepository(session)
    counter = {"code": 2200000}

    def _factory(name: str, *, url: str | None = None, confirmed: bool = False):
        from datetime import UTC, datetime

        from a11y_piaui.enums import CollectionStatus, ConfirmationStatus, UrlSource

        counter["code"] += 1
        municipality, _ = repo.upsert_from_ibge(
            ibge_code=counter["code"], name=name, slug=slugify(name)
        )
        session.flush()
        if url is not None:
            municipality.site.url = url
            if confirmed:
                municipality.site.url_source = UrlSource.MANUAL
                municipality.site.confirmation_status = ConfirmationStatus.MANUALLY_CONFIRMED
                municipality.site.confirmed_at = datetime.now(UTC)
                municipality.site.confirmation_source = "fixture"
                municipality.site.collection_status = CollectionStatus.EVALUABLE
            else:
                municipality.site.confirmation_status = ConfirmationStatus.AUTO_SELECTED
        session.commit()
        return municipality

    return _factory
