from __future__ import annotations

import pytest

from ingestion.sources import ibge, oni, power, zarc

POWER_CSV = """-BEGIN HEADER-
NASA/POWER Source Native Resolution Daily Data
elevation from MERRA-2: Average for 0.5 x 0.625 degree lat/lon region = 523.8 meters
The value for missing source data: -999
-END HEADER-
YEAR,DOY,T2M_MAX,T2M_MIN,T2M,PRECTOTCORR,ALLSKY_SFC_SW_DWN,RH2M
1991,1,30.51,15.44,22.91,0.0,29.38,66.11
1991,2,31.43,17.58,24.31,-999,18.31,69.06
"""


def test_power_parse_keeps_text_and_reads_elevation() -> None:
    df, elevation = power.parse_csv(POWER_CSV)
    assert elevation == "523.8"
    assert list(df.columns[:2]) == ["YEAR", "DOY"]
    assert df.loc[1, "PRECTOTCORR"] == "-999"  # ausente fica como veio; vira NULL na Silver
    assert len(df) == 2


def test_power_parse_rejects_error_page() -> None:
    with pytest.raises(RuntimeError, match="cabeçalho"):
        power.parse_csv('{"messages": ["erro"]}')


def test_power_url_has_point_and_all_parameters() -> None:
    url = power.build_url(-24.96, -53.46, "19910101", "20261031")
    assert "latitude=-24.9600" in url
    assert "longitude=-53.4600" in url
    assert "parameters=" + ",".join(power.PARAMETERS) in url
    assert "time-standard=LST" in url


def test_oni_parse_and_validates_header() -> None:
    texto = " SEAS  YR   TOTAL   ANOM\n  DJF 1950  25.01  -1.32\n  JFM 1950  25.36  -1.20\n"
    df = oni.parse(texto)
    assert df.to_dict("records")[0] == {
        "SEAS": "DJF",
        "YR": "1950",
        "TOTAL": "25.01",
        "ANOM": "-1.32",
    }
    with pytest.raises(RuntimeError):
        oni.parse("ANO MES VALOR\n1950 1 0.1\n")


def test_zarc_resource_for_safra() -> None:
    recursos = [
        zarc.Resource("Tábua de risco - Safra 2024/2025", "http://x/a.csv", None),
        zarc.Resource("Tábua de risco - Safra 2025/2026", "http://x/b.csv", None),
    ]
    assert zarc.resource_for_safra(recursos, "2025/2026").slug == "b.csv"
    with pytest.raises(RuntimeError, match="não encontrada"):
        zarc.resource_for_safra(recursos, "1999/2000")


def test_pontos_representativos_uses_interior_point_for_concave_shape() -> None:
    # Um "C" (côncavo): o centroide cai no vão, fora do polígono
    c_shape = [[0, 0], [3, 0], [3, 1], [1, 1], [1, 2], [3, 2], [3, 3], [0, 3], [0, 0]]
    quadrado = [[10, 10], [11, 10], [11, 11], [10, 11], [10, 10]]
    geojson = {
        "type": "FeatureCollection",
        "features": [
            {
                "properties": {"codarea": "1"},
                "geometry": {"type": "Polygon", "coordinates": [c_shape]},
            },
            {
                "properties": {"codarea": "2"},
                "geometry": {"type": "Polygon", "coordinates": [quadrado]},
            },
        ],
    }
    df = ibge.pontos_representativos(geojson).set_index("codarea")
    assert df.loc["1", "metodo_ponto"] == "ponto_interno"
    assert df.loc["2", "metodo_ponto"] == "centroide"
    assert df.loc["2", "ponto_lat"] == "10.50000"
    assert float(df.loc["2", "area_km2_aprox"]) > 0
