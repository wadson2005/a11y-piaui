"""Painel HTML (reporting/dashboard.py): dados reais do banco de teste,
estrutura acessivel e descricoes textuais coerentes com os numeros."""

from __future__ import annotations

import re
from html.parser import HTMLParser

import pytest

from a11y_piaui.enums import EvaluationRunStatus, RunTrigger, SiteEvaluationStatus
from a11y_piaui.persistence.repositories import EvaluationRepository
from a11y_piaui.reporting import dashboard as dash

_URL = "https://exemplo.pi.gov.br/"


def _seed(session, make_municipality, outcome_factory, axe_payload) -> int:
    repo = EvaluationRepository(session)
    names = ("Teresina", "Parnaíba", "Pau D'Arco <do Piauí>")
    muns = [make_municipality(n, url=_URL, confirmed=True) for n in names]
    run = repo.create_run(trigger=RunTrigger.FULL, total_targets=len(muns))
    repo.persist_outcome(run.id, outcome_factory(muns[0], axe_payload))
    repo.persist_outcome(run.id, outcome_factory(muns[1], axe_payload))
    repo.persist_outcome(
        run.id,
        outcome_factory(muns[2], None, status=SiteEvaluationStatus.DNS_ERROR,
                        error_type="dns_error"),
    )
    repo.finish_run(run, EvaluationRunStatus.COMPLETED)
    session.commit()
    return run.id


class _Audit(HTMLParser):
    """Coleta o necessario para checar a estrutura acessivel."""

    def __init__(self) -> None:
        super().__init__()
        self.tables = self.captions = self.col_headers = self.row_headers = 0
        self.img_labels: list[str] = []
        self.ids: list[str] = []
        self.html_lang = None

    def handle_starttag(self, tag, attrs):  # noqa: ANN001
        a = dict(attrs)
        if "id" in a:
            self.ids.append(a["id"])
        if tag == "html":
            self.html_lang = a.get("lang")
        elif tag == "table":
            self.tables += 1
        elif tag == "caption":
            self.captions += 1
        elif tag == "th":
            if a.get("scope") == "col":
                self.col_headers += 1
            elif a.get("scope") == "row":
                self.row_headers += 1
        if a.get("role") == "img":
            self.img_labels.append(a.get("aria-label") or "")


@pytest.fixture
def html(session, make_municipality, outcome_factory, axe_payload) -> str:
    run_id = _seed(session, make_municipality, outcome_factory, axe_payload)
    return dash.render(dash.collect(session, run_id))


def test_structure_is_accessible(html):
    audit = _Audit()
    audit.feed(html)
    assert audit.html_lang == "pt-BR"
    assert audit.tables >= 5 and audit.captions == audit.tables
    assert audit.col_headers > 0 and audit.row_headers > 0
    # todo grafico tem rotulo textual nao vazio
    assert audit.img_labels and all(len(label) > 20 for label in audit.img_labels)
    assert len(audit.ids) == len(set(audit.ids)), "ids duplicados quebram aria-labelledby"
    assert html.count("<h1") == 1


def test_municipality_names_are_escaped(html):
    assert "<do Piauí>" not in html
    assert "Pau D&#x27;Arco &lt;do Piauí&gt;" in html


def test_every_municipality_listed_including_failures(html):
    assert "Todos os municípios (3)" in html
    assert "Pendente: aguarda 2ª tentativa" in html
    assert "Resultados preliminares" in html  # ha municipio pendente


def test_dashboard_without_pending_has_no_notice(session, make_municipality, outcome_factory,
                                                 axe_payload):
    repo = EvaluationRepository(session)
    mun = make_municipality("Teresina", url=_URL, confirmed=True)
    run = repo.create_run(trigger=RunTrigger.FULL, total_targets=1)
    repo.persist_outcome(run.id, outcome_factory(mun, axe_payload))
    repo.finish_run(run, EvaluationRunStatus.COMPLETED)
    session.commit()
    out = dash.render(dash.collect(session, run.id))
    assert "Resultados preliminares" not in out


def test_collect_unknown_run_raises(session):
    with pytest.raises(ValueError, match="nao encontrada"):
        dash.collect(session, 999)


def test_export_writes_file(session, make_municipality, outcome_factory, axe_payload, tmp_path):
    run_id = _seed(session, make_municipality, outcome_factory, axe_payload)
    out = dash.export_dashboard(session, run_id, tmp_path / "sub" / "painel.html")
    assert out.read_text(encoding="utf-8").startswith("<!doctype html>")


def test_bar_widths_stay_within_axis(html):
    widths = [float(w) for w in re.findall(r"--w:([\d.]+)%", html)]
    assert widths and all(0 <= w <= 100 for w in widths)


@pytest.mark.parametrize(
    ("max_value", "expected"),
    [(0, (1.0, 1.0)), (3, (3.0, 1.0)), (70.1, (80.0, 20.0)), (3776, (4000.0, 1000.0)),
     (177, (200.0, 50.0))],
)
def test_nice_axis_covers_max(max_value, expected):
    top, step = dash.nice_axis(max_value)
    assert (top, step) == expected
    assert top >= max_value


def test_number_formatting_pt_br():
    assert dash.fmt_int(4920) == "4.920"
    assert dash.fmt_dec(1234.56) == "1.234,6"
    assert dash.fmt_pct(124, 177) == "70,1%"
    assert dash.fmt_pct(1, 0) == "0,0%"
    assert dash.join_pt(["a", "b", "c"]) == "a, b e c"


def test_descriptions_match_data():
    impact = {"critical": 1144, "serious": 3776, "moderate": 0, "minor": 0, "unknown": 0}
    text = dash.describe_impact(impact)
    assert "3.776 (76,7%)" in text and "1.144 (23,3%)" in text
    assert "moderado ou menor" in text
    assert "mediana de 2,5" in dash.describe_distribution([0, 2, 3, 5])
    assert "1 portal (25,0%) não teve" in dash.describe_distribution([0, 2, 3, 5])
    assert dash.describe_rules([], 10).startswith("Nenhuma")
    assert dash.describe_distribution([]).startswith("Nenhum")
