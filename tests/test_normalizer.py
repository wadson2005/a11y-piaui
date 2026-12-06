"""Normalização do payload do axe-core."""

from __future__ import annotations

from a11y_piaui.accessibility.normalizer import normalize_axe_payload
from a11y_piaui.enums import ResultGroup


def test_counts_por_grupo(axe_payload):
    result = normalize_axe_payload(axe_payload)
    assert result.violations_count == 3
    assert result.incomplete_count == 1
    assert result.passes_count == 2
    assert result.inapplicable_count == 1
    # 2 nós em image-alt + 1 em color-contrast + 1 em link-name
    assert result.violation_nodes_count == 4


def test_incomplete_nunca_conta_como_violation(axe_payload):
    result = normalize_axe_payload(axe_payload)
    incomplete = [r for r in result.rules if r.result_group == ResultGroup.INCOMPLETE]
    violations = [r for r in result.rules if r.result_group == ResultGroup.VIOLATIONS]
    assert len(incomplete) == 1
    assert result.violations_count == len(violations) == 3
    # color-contrast aparece nos dois grupos, sem soma cruzada
    assert result.incomplete_count == 1


def test_tags_preservadas_verbatim(axe_payload):
    result = normalize_axe_payload(axe_payload)
    image_alt = next(r for r in result.rules if r.rule_id == "image-alt")
    assert image_alt.tags == ["cat.text-alternatives", "wcag2a", "wcag111", "section508", "ACT"]
    assert image_alt.impact == "critical"
    assert image_alt.help_url.endswith("/image-alt")


def test_html_truncado_conforme_limite(axe_payload):
    result = normalize_axe_payload(axe_payload, html_max_chars=30)
    image_alt = next(r for r in result.rules if r.rule_id == "image-alt")
    long_node = image_alt.nodes[1]
    assert long_node.html_truncated is True
    assert len(long_node.html) == 30
    short_node = image_alt.nodes[0]
    assert short_node.html_truncated is False


def test_passes_sem_nos_por_padrao(axe_payload):
    result = normalize_axe_payload(axe_payload, normalize_pass_nodes=False)
    passes = [r for r in result.rules if r.result_group == ResultGroup.PASSES]
    assert passes and all(p.nodes == [] for p in passes)
    # nodes_count ainda reflete o bruto
    assert all(p.nodes_count == 1 for p in passes)


def test_passes_com_nos_quando_habilitado(axe_payload):
    result = normalize_axe_payload(axe_payload, normalize_pass_nodes=True)
    passes = [r for r in result.rules if r.result_group == ResultGroup.PASSES]
    assert all(len(p.nodes) == p.nodes_count for p in passes)


def test_payload_parcial_nao_quebra():
    result = normalize_axe_payload({"violations": []})
    assert result.violations_count == 0
    assert result.passes_count == 0
    assert result.rules == []
