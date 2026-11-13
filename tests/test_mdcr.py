from __future__ import annotations

import httpx
import pytest

from ingestion.sources import mdcr

CSV_HEADER = ",".join(mdcr.CUSTEIO_MUNICIPIO_COLUMNS)
CSV_ROW = (
    'JANDAIA DO SUL,"""TRIGO""",04,2018,0001,1,0201,2,19,"156434,7",7100,28594,1,01,4112108,'
    '"120,97"'
)


def test_filter_eq_joins_with_and_and_escapes_quotes() -> None:
    assert mdcr.odata_filter_eq(cdEstado="19", AnoEmissao="2023") == (
        "cdEstado eq '19' and AnoEmissao eq '2023'"
    )
    assert mdcr.odata_filter_eq(Municipio="PAU D'ALHO") == "Municipio eq 'PAU D''ALHO'"


def test_build_url_encodes_space_as_percent20_and_never_sends_skip() -> None:
    url = mdcr.build_url("CusteioMunicipioProduto", top=10, odata_filter="cdEstado eq '19'")
    assert "+" not in url  # '+' é lido literalmente pelo Olinda -> HTTP 400
    assert "cdEstado%20eq%20'19'" in url
    assert "$skip" not in url  # $skip derruba o serviço (HTTP 500)
    assert "$format=text/csv" in url


def test_parse_csv_keeps_everything_as_text() -> None:
    df = mdcr.parse_csv(f"{CSV_HEADER}\n{CSV_ROW}\n")
    assert list(df.columns) == list(mdcr.CUSTEIO_MUNICIPIO_COLUMNS)
    row = df.iloc[0]
    assert row["VlCusteio"] == "156434,7"  # decimal BR preservado na Bronze
    assert row["MesEmissao"] == "04"  # zero à esquerda preservado
    assert row["nomeProduto"] == '"TRIGO"'  # aspas embutidas vêm da fonte


def test_parse_csv_raises_on_olinda_error_body() -> None:
    with pytest.raises(RuntimeError, match="Olinda"):
        mdcr.parse_csv('/*{\n  "codigo" : 500,\n  "mensagem" : "Erro desconhecido"\n}*/')


def _client(body: str) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(lambda req: httpx.Response(200, text=body)))


def test_fetch_partition_returns_rows_below_top() -> None:
    with _client(f"{CSV_HEADER}\n{CSV_ROW}\n") as client:
        fetched = mdcr.fetch_partition(client, "X", odata_filter="a eq 'b'", top=5)
    assert len(fetched.df) == 1
    assert len(fetched.sha256) == 64
    assert "%20eq%20" in fetched.url


def test_fetch_partition_fails_when_columns_change() -> None:
    with (
        _client("Municipio,outra\nX,1\n") as client,
        pytest.raises(RuntimeError, match="colunas ausentes"),
    ):
        mdcr.fetch_partition(client, "X", odata_filter="a eq 'b'", top=5)


def test_fetch_partition_fails_when_response_fills_top() -> None:
    with (
        _client(f"{CSV_HEADER}\n{CSV_ROW}\n{CSV_ROW}\n") as client,
        pytest.raises(mdcr.PartitionTooLargeError),
    ):
        mdcr.fetch_partition(client, "X", odata_filter="a eq 'b'", top=2)
