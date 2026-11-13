"""NASA POWER: clima diário por ponto (API temporal/daily/point), sem cadastro.

Verificado em 2026-11-13 (ponto -24.96, -53.46):
- GET .../api/temporal/daily/point?parameters=...&community=AG&latitude=..&longitude=..
  &start=AAAAMMDD&end=AAAAMMDD&format=CSV&time-standard=LST -> CSV com bloco de cabeçalho
  entre "-BEGIN HEADER-" e "-END HEADER-", depois YEAR,DOY,<parâmetros>.
- 35 anos x 6 parâmetros em ~2 s / 570 KB. Valor ausente declarado: -999 (nenhum no teste).
- Resolução nativa: MERRA-2 0,5° x 0,625° (temperatura, chuva, umidade); radiação do CERES.
  Municípios vizinhos podem cair na mesma célula e receber séries idênticas.
"""

from __future__ import annotations

import io
import re
from urllib.parse import urlencode

import httpx
import pandas as pd

from ingestion.http import get_text

BASE_URL = "https://power.larc.nasa.gov/api/temporal/daily/point"
PARAMETERS = ("T2M_MAX", "T2M_MIN", "T2M", "PRECTOTCORR", "ALLSKY_SFC_SW_DWN", "RH2M")
MISSING = "-999"

_ELEVATION_RE = re.compile(r"elevation from MERRA-2:.*?=\s*(-?[\d.]+)\s*meters")


def build_url(lat: float, lon: float, start: str, end: str) -> str:
    params = {
        "parameters": ",".join(PARAMETERS),
        "community": "AG",
        "latitude": f"{lat:.4f}",
        "longitude": f"{lon:.4f}",
        "start": start,
        "end": end,
        "format": "CSV",
        "time-standard": "LST",  # dia local, coerente com "dia de chuva" do produtor
    }
    return f"{BASE_URL}?{urlencode(params, safe=',')}"


def parse_csv(text: str) -> tuple[pd.DataFrame, str | None]:
    """Separa cabeçalho e dados. Retorna (dados como texto, elevação MERRA-2 em m)."""
    if "-END HEADER-" not in text:
        raise RuntimeError(f"POWER: resposta sem cabeçalho esperado: {text[:200]!r}")
    header, body = text.split("-END HEADER-", 1)
    match = _ELEVATION_RE.search(header)
    df = pd.read_csv(io.StringIO(body.strip()), dtype=str, keep_default_na=False)
    expected = {"YEAR", "DOY", *PARAMETERS}
    missing = expected - set(df.columns)
    if missing:
        raise RuntimeError(f"POWER: colunas ausentes {sorted(missing)}")
    return df, (match.group(1) if match else None)


def fetch(client: httpx.Client, lat: float, lon: float, start: str, end: str) -> pd.DataFrame:
    df, elevation = parse_csv(get_text(client, build_url(lat, lon, start, end)))
    df["elevacao_merra2_m"] = elevation
    return df
