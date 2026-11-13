"""IPCA (IBGE, via SGS/BCB): variação mensal (%), série 433. Usado para deflacionar valores.

Verificado em 2026-11-13: GET bcdata.sgs.433/dados?formato=json devolve
[{"data": "dd/mm/aaaa", "valor": "0.58"}, ...] com decimal em ponto; 262 meses de 2005-01
a 2026-10.
"""

from __future__ import annotations

import httpx
import pandas as pd

from ingestion.http import get_json

SGS_SERIE_IPCA = 433
SGS_URL = f"https://api.bcb.gov.br/dados/serie/bcdata.sgs.{SGS_SERIE_IPCA}/dados"
SGS_DATA_INICIAL = "01/01/2005"  # cobre a primeira safra do PSR (2006/07) com folga


def build_params(data_final: str) -> dict[str, str]:
    return {"formato": "json", "dataInicial": SGS_DATA_INICIAL, "dataFinal": data_final}


def fetch(client: httpx.Client, data_final: str) -> pd.DataFrame:
    payload = get_json(client, SGS_URL, params=build_params(data_final))
    if not isinstance(payload, list) or not payload:
        raise RuntimeError(f"SGS {SGS_SERIE_IPCA}: resposta vazia ou inesperada")
    df = pd.DataFrame(payload, dtype=str)
    missing = {"data", "valor"} - set(df.columns)
    if missing:
        raise RuntimeError(f"SGS {SGS_SERIE_IPCA}: colunas ausentes {missing}")
    return df[["data", "valor"]]
