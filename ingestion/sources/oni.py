"""ONI (Oceanic Niño Index), NOAA CPC: anomalia trimestral móvel de TSM no Niño 3.4.

Verificado em 2026-11-13: texto em colunas separadas por espaço, "SEAS YR TOTAL ANOM",
de DJF/1950 até a última estação publicada (ASO/2026 = +2,46).
"""

from __future__ import annotations

import httpx
import pandas as pd

from ingestion.http import get_text

URL = "https://www.cpc.ncep.noaa.gov/data/indices/oni.ascii.txt"
COLUMNS = ("SEAS", "YR", "TOTAL", "ANOM")
SEASONS = ("DJF", "JFM", "FMA", "MAM", "AMJ", "MJJ", "JJA", "JAS", "ASO", "SON", "OND", "NDJ")


def parse(text: str) -> pd.DataFrame:
    lines = [ln.split() for ln in text.strip().splitlines() if ln.strip()]
    if not lines or tuple(lines[0]) != COLUMNS:
        raise RuntimeError(f"ONI: cabeçalho inesperado: {lines[:1]}")
    rows = [ln for ln in lines[1:] if len(ln) == len(COLUMNS)]
    df = pd.DataFrame(rows, columns=list(COLUMNS), dtype=str)
    unknown = set(df["SEAS"]) - set(SEASONS)
    if unknown:
        raise RuntimeError(f"ONI: estações desconhecidas {unknown}")
    return df


def fetch(client: httpx.Client) -> pd.DataFrame:
    return parse(get_text(client, URL))
