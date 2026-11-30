"""Formatação de valores para leitura humana (pt-BR): usada pelo dashboard."""

from __future__ import annotations

import math


def _num(v: float, casas: int) -> str:
    """Número com separadores brasileiros (1.234,5)."""
    texto = f"{v:,.{casas}f}"
    return texto.replace(",", "_").replace(".", ",").replace("_", ".")


def brl(v: float | None, casas: int | None = None) -> str:
    """R$ abreviado: bi, mi, mil. casas=None escolhe 2 para bi e 0 para o resto."""
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return "—"
    a = abs(v)
    if a >= 1e9:
        return f"R$ {_num(v / 1e9, 2 if casas is None else casas)} bi"
    if a >= 1e6:
        return f"R$ {_num(v / 1e6, 0 if casas is None else casas)} mi"
    if a >= 1e3:
        return f"R$ {_num(v / 1e3, 0 if casas is None else casas)} mil"
    return f"R$ {_num(v, 0 if casas is None else casas)}"


def pct(v: float | None, casas: int = 1, sinal: bool = False) -> str:
    """Fração -> porcentagem (0,0238 -> '2,4%')."""
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return "—"
    texto = _num(100 * v, casas) + "%"
    return f"+{texto}" if sinal and v > 0 else texto
