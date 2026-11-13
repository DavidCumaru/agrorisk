from __future__ import annotations

from pathlib import Path

import duckdb
import pytest

from ingestion.sources import psr

# Linhas sintéticas no layout real (38 colunas), sem dados de pessoas reais.
HEADER = (
    "NM_RAZAO_SOCIAL;CD_PROCESSO_SUSEP;NR_PROPOSTA;ID_PROPOSTA;DT_PROPOSTA;DT_INICIO_VIGENCIA;"
    "DT_FIM_VIGENCIA;NM_SEGURADO;NR_DOCUMENTO_SEGURADO;NM_MUNICIPIO_PROPRIEDADE;"
    "SG_UF_PROPRIEDADE;LATITUDE;NR_GRAU_LAT;NR_MIN_LAT;NR_SEG_LAT;LONGITUDE;NR_GRAU_LONG;"
    "NR_MIN_LONG;NR_SEG_LONG;NR_DECIMAL_LATITUDE;NR_DECIMAL_LONGITUDE;NM_CLASSIF_PRODUTO;"
    "NM_CULTURA_GLOBAL;NR_AREA_TOTAL;NR_ANIMAL;NR_PRODUTIVIDADE_ESTIMADA;"
    "NR_PRODUTIVIDADE_SEGURADA;NivelDeCobertura;VL_LIMITE_GARANTIA;VL_PREMIO_LIQUIDO;PE_TAXA;"
    "VL_SUBVENCAO_FEDERAL;NR_APOLICE;DT_APOLICE;ANO_APOLICE;CD_GEOCMU;VALOR_INDENIZAÇÃO;"
    "EVENTO_PREPONDERANTE"
)


def _row(nome_segurado: str, municipio: str, indenizacao: str, evento: str) -> str:
    return (
        f"Seguradora X;1;10;100;01/09/2023;01/10/2023;30/04/2024;{nome_segurado};***00000000;"
        f"{municipio};PR;-;-;-;-;-;-;-;-;-;-;CUSTEIO;Soja;12,5;;3600;2520;0,7;50000;2500,5;"
        f"0,05;1000;1;02/10/2023;2023;4106902;{indenizacao};{evento}"
    )


def _write_latin1_with_utf8_island(path: Path) -> None:
    """Reproduz o arquivo real: Latin-1 com trechos UTF-8 e um byte de controle C1 (0x8D)."""
    body = HEADER.encode("latin-1") + b"\r\n"
    # Nome com texto já em UTF-8 (b"\xc3\x83" = 'Ã' em UTF-8) + byte 0x8D, como no PSR.
    body += (
        _row("JO\x00O", "Maringá", "-", "-")
        .encode("latin-1")
        .replace(b"JO\x00O", b"JO\xc3\x83O CA\x8dNTIA")
        + b"\r\n"
    )
    body += _row("FULANO", "São Jorge", "12000,75", " SECA").encode("latin-1") + b"\r\n"
    path.write_bytes(body)


def test_period_from_name() -> None:
    assert psr.period_from_name("PSR - 2006 a 2015") == "2006_2015"
    assert psr.period_from_name("PSR - 2025") == "2025"
    with pytest.raises(ValueError):
        psr.period_from_name("Dicionário de Dados")


def test_transcode_is_lossless_and_readable_by_duckdb(tmp_path: Path) -> None:
    src = tmp_path / "psr.csv"
    _write_latin1_with_utf8_island(src)
    dst = psr.transcode_latin1_to_utf8(src, tmp_path / "utf8" / "psr.csv", chunk_size=7)

    # Sem perda: volta exatamente aos bytes originais.
    assert dst.read_bytes().decode("utf-8").encode("latin-1") == src.read_bytes()

    rows = duckdb.sql(
        f"SELECT NM_MUNICIPIO_PROPRIEDADE, VALOR_INDENIZAÇÃO, EVENTO_PREPONDERANTE "
        f"FROM {psr.read_csv_sql(dst)} ORDER BY ID_PROPOSTA, NM_MUNICIPIO_PROPRIEDADE"
    ).fetchall()
    assert ("Maringá", "-", "-") in rows
    # Tudo VARCHAR na Bronze: decimal BR e espaço à esquerda do evento preservados.
    assert ("São Jorge", "12000,75", " SECA") in rows


def test_duckdb_latin1_reader_rejects_real_file_layout(tmp_path: Path) -> None:
    """Documenta por que a transcodificação existe (se o DuckDB mudar, o teste avisa)."""
    src = tmp_path / "psr.csv"
    _write_latin1_with_utf8_island(src)
    p = str(src).replace("\\", "/")
    with pytest.raises(duckdb.InvalidInputException):
        duckdb.sql(
            f"SELECT * FROM read_csv('{p}', delim=';', header=true, encoding='latin-1')"
        ).fetchall()
