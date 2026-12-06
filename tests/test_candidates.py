"""Geracao de URLs candidatas por heurística."""

from __future__ import annotations

from a11y_piaui.discovery.candidates import domain_token, heuristic_candidates, short_token
from a11y_piaui.discovery.ibge import slugify


def test_slugify_remove_acentos_e_espacos():
    assert slugify("São João do Piauí") == "sao-joao-do-piaui"
    assert slugify("Olho D'Água do Piauí") == "olho-d-agua-do-piaui"
    assert slugify("Acauã") == "acaua"


def test_domain_token_apenas_alfanumerico():
    assert domain_token("Olho D'Água do Piauí") == "olhodaguadopiaui"
    assert domain_token("São Raimundo Nonato") == "saoraimundononato"


def test_short_token_remove_conectivos_e_sufixo_piaui():
    assert short_token("São João do Piauí") == "saojoao"
    assert short_token("Ribeira do Piauí") == "ribeira"
    assert short_token("Teresina") == "teresina"


def test_heuristic_candidates_prioriza_pi_gov_br():
    cands = heuristic_candidates("Teresina")
    assert cands[0] == "https://teresina.pi.gov.br"
    assert "https://www.teresina.pi.gov.br" in cands
    assert all(c.startswith("https://") for c in cands)
    assert len(cands) == len(set(cands))  # sem duplicatas


def test_heuristic_candidates_nome_composto():
    cands = heuristic_candidates("São João do Piauí")
    assert "https://saojoaodopiaui.pi.gov.br" in cands
    assert "https://saojoao.pi.gov.br" in cands


def test_heuristic_candidates_nao_duplica_piaui_no_sufixo_pi():
    """Bug de produção: para nomes que já terminam em 'Piaui', o padrão
    '{token}pi.pi.gov.br' aplicado ao domain_token (que preserva 'piaui')
    gerava 'boqueiraodopiauipi.pi.gov.br' (inválido, nunca resolvia) -- a
    causa do município ter parado em needs_manual_review numa coleta real."""
    cands = heuristic_candidates("Boqueirão do Piauí")
    assert not any("piauipi." in c for c in cands), cands
    assert "https://boqueiraodopiaui.pi.gov.br" in cands


def test_heuristic_candidates_mantem_padrao_pi_para_nomes_sem_piaui():
    """O padrão '{token}pi.pi.gov.br' continua sendo gerado normalmente
    quando o nome NÃO termina em 'piaui' -- e só mais uma hipótese a
    validar via HTTP, não uma URL assumida como correta."""
    cands = heuristic_candidates("Currais")
    assert "https://curraispi.pi.gov.br" in cands
