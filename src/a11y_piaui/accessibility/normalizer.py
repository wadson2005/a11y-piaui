"""Normalização do payload do axe-core em estruturas consultáveis.

Regras (alinhadas a metodologia do TCC):

* As tags do axe-core são preservadas VERBATIM (nenhuma classificação inventada).
* ``incomplete`` e normalizado em grupo próprio; JAMAIS somado a ``violations``.
* O HTML de cada no e truncado para as tabelas normalizadas; o conteúdo
  integral permanece no payload bruto.
* ``passes``/``inapplicable`` tem seus nós normalizados apenas se
  ``normalize_pass_nodes=True``; caso contrário ficam só no bruto.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from a11y_piaui.dto import NormalizedAxeResult, NormalizedNode, NormalizedRule
from a11y_piaui.enums import ResultGroup

_GROUPS: tuple[ResultGroup, ...] = (
    ResultGroup.VIOLATIONS,
    ResultGroup.INCOMPLETE,
    ResultGroup.PASSES,
    ResultGroup.INAPPLICABLE,
)
_NODE_GROUPS_ALWAYS = {ResultGroup.VIOLATIONS, ResultGroup.INCOMPLETE}


def _clean_str(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _collect_check_messages(node: dict) -> dict | None:
    out: dict[str, list[str]] = {}
    for kind in ("any", "all", "none"):
        checks = node.get(kind) or []
        msgs = [m for c in checks if (m := _clean_str(c.get("message")))]
        if msgs:
            out[kind] = msgs
    return out or None


def _normalize_node(node: dict, *, html_max_chars: int) -> NormalizedNode:
    html = node.get("html")
    truncated = False
    if isinstance(html, str) and len(html) > html_max_chars:
        html = html[:html_max_chars]
        truncated = True
    target = node.get("target")
    if not isinstance(target, list):
        target = [target] if target is not None else []
    return NormalizedNode(
        target=target,
        html=_clean_str(html),
        html_truncated=truncated,
        impact=_clean_str(node.get("impact")),
        failure_summary=_clean_str(node.get("failureSummary")),
        check_messages=_collect_check_messages(node),
    )


def _normalize_rule(
    rule: dict,
    group: ResultGroup,
    *,
    html_max_chars: int,
    include_nodes: bool,
) -> NormalizedRule:
    raw_nodes: list[dict] = rule.get("nodes") or []
    raw_tags = rule.get("tags")
    tags = (
        [str(t) for t in raw_tags]
        if isinstance(raw_tags, Iterable) and not isinstance(raw_tags, str)
        else []
    )
    nodes: list[NormalizedNode] = (
        [_normalize_node(n, html_max_chars=html_max_chars) for n in raw_nodes]
        if include_nodes
        else []
    )
    return NormalizedRule(
        result_group=group,
        rule_id=str(rule.get("id", "")).strip() or "unknown",
        impact=_clean_str(rule.get("impact")),
        description=_clean_str(rule.get("description")),
        help=_clean_str(rule.get("help")),
        help_url=_clean_str(rule.get("helpUrl")),
        tags=tags,
        nodes_count=len(raw_nodes),
        nodes=nodes,
    )


def normalize_axe_payload(
    payload: dict,
    *,
    html_max_chars: int = 2_000,
    normalize_pass_nodes: bool = False,
) -> NormalizedAxeResult:
    """Converte o payload de ``axe.run()`` em ``NormalizedAxeResult``.

    Não lança exceção para payload parcial: grupos ausentes viram lista vazia.
    """
    if not isinstance(payload, dict):
        raise TypeError("payload do axe-core deve ser um dict")

    rules: list[NormalizedRule] = []
    counts: dict[ResultGroup, int] = {g: 0 for g in _GROUPS}
    violation_nodes = 0

    for group in _GROUPS:
        entries = payload.get(group.value) or []
        if not isinstance(entries, list):
            continue
        counts[group] = len(entries)
        include_nodes = group in _NODE_GROUPS_ALWAYS or normalize_pass_nodes
        for rule in entries:
            if not isinstance(rule, dict):
                continue
            normalized = _normalize_rule(
                rule, group, html_max_chars=html_max_chars, include_nodes=include_nodes
            )
            if group is ResultGroup.VIOLATIONS:
                violation_nodes += normalized.nodes_count
            rules.append(normalized)

    return NormalizedAxeResult(
        rules=rules,
        violations_count=counts[ResultGroup.VIOLATIONS],
        incomplete_count=counts[ResultGroup.INCOMPLETE],
        passes_count=counts[ResultGroup.PASSES],
        inapplicable_count=counts[ResultGroup.INAPPLICABLE],
        violation_nodes_count=violation_nodes,
    )
