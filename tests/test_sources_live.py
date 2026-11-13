"""Testes de contrato contra as APIs reais. Fora do CI padrão: `uv run pytest -m network`.

Servem para detectar cedo quando uma fonte muda (recurso renomeado, coluna nova...).
"""

from __future__ import annotations

import pytest

from ingestion import config
from ingestion.http import get_text, make_client
from ingestion.sources import mdcr, oni, power, psr, zarc

pytestmark = pytest.mark.network


def test_psr_ckan_lists_the_three_csv_periods() -> None:
    with make_client(timeout_s=60) as client:
        csvs = psr.csv_resources(psr.list_resources(client))
    periods = {psr.period_from_name(r.name) for r in csvs}
    assert {"2006_2015", "2016_2024", "2025"} <= periods


def test_mdcr_metadata_still_has_custeio_municipio_columns() -> None:
    with make_client(timeout_s=60) as client:
        xml = get_text(client, f"{mdcr.ODATA_BASE}/$metadata")
    assert 'EntitySet Name="CusteioMunicipioProduto"' in xml
    for col in mdcr.CUSTEIO_MUNICIPIO_COLUMNS:
        assert f'Property Name="{col}"' in xml


def test_power_point_still_returns_expected_parameters() -> None:
    with make_client(timeout_s=120) as client:
        df = power.fetch(client, -24.96, -53.46, "20240101", "20240107")
    assert len(df) == 7
    assert set(power.PARAMETERS) <= set(df.columns)


def test_oni_header_and_recent_seasons() -> None:
    with make_client(timeout_s=60) as client:
        df = oni.fetch(client)
    assert int(df["YR"].max()) >= 2025


def test_zarc_reference_safra_exists() -> None:
    with make_client(timeout_s=60) as client:
        res = zarc.resource_for_safra(zarc.list_resources(client), config.ZARC_SAFRA_REFERENCIA)
    assert res.url.endswith(".csv")
