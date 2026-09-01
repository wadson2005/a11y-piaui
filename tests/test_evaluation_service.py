"""Orquestracao da execucao: isolamento de falhas, persistencia incremental, resume."""

from __future__ import annotations

import pytest

from a11y_piaui.accessibility.normalizer import normalize_axe_payload
from a11y_piaui.db.base import session_scope
from a11y_piaui.db.models import SiteEvaluation
from a11y_piaui.dto import EvaluationOutcome
from a11y_piaui.enums import EvaluationRunStatus, SiteEvaluationStatus
from a11y_piaui.evaluation.service import EvaluationService

pytestmark = pytest.mark.asyncio


class FakeEvaluator:
    """SiteEvaluator de teste: comportamento por slug ('ok' | 'fail' | 'raise')."""

    def __init__(self, behavior: dict[str, str], payload: dict) -> None:
        self.behavior = behavior
        self.payload = payload
        self.calls: list[str] = []

    async def evaluate(self, target) -> EvaluationOutcome:  # noqa: ANN001
        self.calls.append(target.slug)
        mode = self.behavior.get(target.slug, "ok")
        if mode == "raise":
            raise RuntimeError("net::ERR_CONNECTION_REFUSED durante navegacao")
        if mode == "fail":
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
            duration_ms=10,
            raw_payload=self.payload,
            normalized=normalize_axe_payload(self.payload),
            axe_version="4.10.2",
        )


async def test_falha_de_um_municipio_nao_interrompe_os_demais(
    session, make_municipality, axe_payload
):
    make_municipality("Teresina", url="https://teresina.pi.gov.br")
    make_municipality("Parnaiba", url="https://parnaiba.pi.gov.br")
    make_municipality("Picos", url="https://picos.pi.gov.br")

    fake = FakeEvaluator({"parnaiba": "raise"}, axe_payload)
    report = await EvaluationService(evaluator=fake).run_full()

    assert report.status == EvaluationRunStatus.COMPLETED
    assert report.total == 3
    assert report.success == 2
    assert report.failed == 1
    assert set(fake.calls) == {"teresina", "parnaiba", "picos"}

    with session_scope() as s:
        rows = s.query(SiteEvaluation).all()
        assert len(rows) == 3
        parnaiba = next(r for r in rows if r.municipality_id and r.error_type == "connection_error")
        assert parnaiba.status == SiteEvaluationStatus.CONNECTION_ERROR


async def test_persistencia_incremental_e_resume(session, make_municipality, axe_payload):
    for name in ("Agua Branca", "Bocaina", "Caxingo"):
        make_municipality(name, url=f"https://{name.lower().replace(' ', '')}.pi.gov.br")

    fake = FakeEvaluator({}, axe_payload)
    first = await EvaluationService(evaluator=fake).run_full(limit=2)
    assert first.total == 2

    with session_scope() as s:
        assert s.query(SiteEvaluation).filter_by(run_id=first.run_id).count() == 2

    fake2 = FakeEvaluator({}, axe_payload)
    resumed = await EvaluationService(evaluator=fake2).resume(first.run_id)

    assert fake2.calls == ["caxingo"]  # apenas o pendente
    with session_scope() as s:
        assert s.query(SiteEvaluation).filter_by(run_id=first.run_id).count() == 3
    assert resumed.run_id == first.run_id


async def test_retry_failed_cria_nova_execucao(session, make_municipality, axe_payload):
    make_municipality("Teresina", url="https://teresina.pi.gov.br")
    make_municipality("Parnaiba", url="https://parnaiba.pi.gov.br")

    fake = FakeEvaluator({"parnaiba": "fail"}, axe_payload)
    first = await EvaluationService(evaluator=fake).run_full()
    assert first.failed == 1

    fake2 = FakeEvaluator({}, axe_payload)
    retry = await EvaluationService(evaluator=fake2).retry_failed(first.run_id)

    assert retry.run_id != first.run_id
    assert fake2.calls == ["parnaiba"]
    with session_scope() as s:
        assert s.query(SiteEvaluation).count() == 3  # 2 da 1a + 1 da retry
