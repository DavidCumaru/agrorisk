"""IBGE Localidades: municípios por UF, com micro/mesorregião e regiões imediata/intermediária.

Verificado em 2026-11-13: GET /api/v1/localidades/estados/41/municipios devolve 399
municípios do PR, todos com microrregiao.mesorregiao preenchidas.
"""

from __future__ import annotations

import io
import math

import httpx
import pandas as pd
from shapely.geometry import shape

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


# ---------------------------------------------------------------------------------------
# Malha municipal (API de malhas v3) e ponto representativo de cada município
# ---------------------------------------------------------------------------------------
# Verificado em 2026-11-13: GeoJSON FeatureCollection, properties = {"codarea": "4100103"},
# geometria Polygon (MultiPolygon é possível em outras UFs). PR = 399 polígonos, 728 KB.
MALHA_URL = (
    "https://servicodados.ibge.gov.br/api/v3/malhas/estados/{uf}"
    "?formato=application/vnd.geo%2Bjson&intrarregiao=municipio&qualidade=intermediaria"
)


def fetch_malha(client: httpx.Client, uf_codigo_ibge: str) -> dict:
    payload = get_json(client, MALHA_URL.format(uf=uf_codigo_ibge))
    if payload.get("type") != "FeatureCollection" or not payload.get("features"):
        raise RuntimeError(f"IBGE malha {uf_codigo_ibge}: GeoJSON vazio ou inesperado")
    return payload


def pontos_representativos(geojson: dict) -> pd.DataFrame:
    """Um ponto por município para consultar o clima.

    Centroide geométrico quando ele cai dentro do polígono; senão (município côncavo ou
    com ilhas), `representative_point()`, que é garantidamente interno. Coordenadas em graus
    (SIRGAS 2000 ~ WGS84 nesta escala). A área usa uma aproximação equiretangular, suficiente
    para descrever o tamanho relativo dos municípios.
    """
    rows = []
    for feat in geojson["features"]:
        geom = shape(feat["geometry"])
        centroid = geom.centroid
        inside = geom.contains(centroid)
        point = centroid if inside else geom.representative_point()
        km_por_grau_lat = 111.32
        km_por_grau_lon = 111.32 * math.cos(math.radians(centroid.y))
        rows.append(
            {
                "codarea": str(feat["properties"]["codarea"]),
                "ponto_lat": f"{point.y:.5f}",
                "ponto_lon": f"{point.x:.5f}",
                "metodo_ponto": "centroide" if inside else "ponto_interno",
                "area_km2_aprox": f"{geom.area * km_por_grau_lat * km_por_grau_lon:.1f}",
                "geometria_wkt": geom.wkt,
            }
        )
    return pd.DataFrame(rows, dtype=str)


# ---------------------------------------------------------------------------------------
# Bioma predominante por município (IBGE, 2024)
# ---------------------------------------------------------------------------------------
# Verificado em 2026-11-13: CSV UTF-8 com BOM, ';', 5.579 municípios, colunas
# "Geocódigo;Nome do município;Sigla da UF;Bioma predominante". O bioma predominante é o de
# maior área no município, segundo o mapa de biomas 1:250.000 (IBGE, 2019).
BIOMA_URL = (
    "https://geoftp.ibge.gov.br/informacoes_ambientais/estudos_ambientais/biomas/documentos/"
    "Bioma_Predominante_por_Municipio_2024.csv"
)
BIOMA_COLUNAS = ("Geocódigo", "Nome do município", "Sigla da UF", "Bioma predominante")


def parse_bioma(texto: str) -> pd.DataFrame:
    df = pd.read_csv(io.StringIO(texto.lstrip("﻿")), sep=";", dtype=str, keep_default_na=False)
    faltando = set(BIOMA_COLUNAS) - set(df.columns)
    if faltando:
        raise RuntimeError(f"IBGE bioma: colunas ausentes {sorted(faltando)}")
    return df
