"""Formatacao numerica pt-BR compartilhada pelas figuras e pelo painel."""

from __future__ import annotations


def fmt_int(value: int | float) -> str:
    """Inteiro com separador de milhar: 6544 -> '6.544'."""
    return f"{int(value):,}".replace(",", ".")


def fmt_dec(value: float, digits: int = 1) -> str:
    """Decimal com virgula e milhar com ponto: 1234.5 -> '1.234,5'."""
    return f"{value:,.{digits}f}".replace(",", "X").replace(".", ",").replace("X", ".")
