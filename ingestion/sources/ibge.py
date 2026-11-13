"""IBGE Localidades: municípios por UF, com micro/mesorregião e regiões imediata/intermediária.

Verificado em 2026-11-13: GET /api/v1/localidades/estados/41/municipios devolve 399
municípios do PR, todos com microrregiao.mesorregiao preenchidas.
"""

from __future__ import annotations

import httpx
import pandas as pd

from ingestion.http import get_json

BASE_URL = "https://servicodados.ibge.gov.br/api/v1/localidades/estados/{uf}/municipios"


def _get(d: dict | None, *keys: str) -> str | None:
    for k in keys:
        if not isinstance(d, dict):
            return None
        d = d.get(k)
    return None if d is None else str(d)


def flatten(municipios: list[dict]) -> pd.DataFrame:
    """Achata o JSON aninhado; todos os campos como texto (contrato da Bronze)."""
    rows = [
        {
            "id": _get(m, "id"),
            "nome": _get(m, "nome"),
            "microrregiao_id": _get(m, "microrregiao", "id"),
            "microrregiao_nome": _get(m, "microrregiao", "nome"),
            "mesorregiao_id": _get(m, "microrregiao", "mesorregiao", "id"),
            "mesorregiao_nome": _get(m, "microrregiao", "mesorregiao", "nome"),
            "uf_id": _get(m, "microrregiao", "mesorregiao", "UF", "id"),
            "uf_sigla": _get(m, "microrregiao", "mesorregiao", "UF", "sigla"),
            "regiao_imediata_id": _get(m, "regiao-imediata", "id"),
            "regiao_imediata_nome": _get(m, "regiao-imediata", "nome"),
            "regiao_intermediaria_id": _get(m, "regiao-imediata", "regiao-intermediaria", "id"),
            "regiao_intermediaria_nome": _get(m, "regiao-imediata", "regiao-intermediaria", "nome"),
        }
        for m in municipios
    ]
    return pd.DataFrame(rows, dtype=str)


def fetch_uf(client: httpx.Client, uf_codigo_ibge: str) -> pd.DataFrame:
    payload = get_json(client, BASE_URL.format(uf=uf_codigo_ibge))
    if not isinstance(payload, list) or not payload:
        raise RuntimeError(f"IBGE: nenhum município para UF {uf_codigo_ibge}")
    return flatten(payload)
