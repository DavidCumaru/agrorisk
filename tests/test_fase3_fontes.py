from __future__ import annotations

import pytest

from ingestion.sources import ibge, sidra_pam

PAYLOAD = [
    {
        "id": "109",
        "variavel": "Área plantada",
        "unidade": "Hectares",
        "resultados": [
            {
                "classificacoes": [{"id": "81", "categoria": {"2713": "Soja (em grão)"}}],
                "series": [
                    {
                        "localidade": {"id": "4104808", "nome": "Cascavel (PR)"},
                        "serie": {"2022": "86600", "2023": "-", "2024": "..."},
                    }
                ],
            }
        ],
    }
]


def test_sidra_flatten_keeps_symbols_as_text() -> None:
    df = sidra_pam.flatten(PAYLOAD, "1612")
    assert len(df) == 3
    linha = df.set_index("ano").loc["2023"]
    assert linha["valor"] == "-"  # zero absoluto: tipado na Silver, não aqui
    assert linha["produto_id"] == "2713"
    assert linha["cd_municipio"] == "4104808"
    assert df.set_index("ano").loc["2024", "valor"] == "..."


def test_sidra_url_encodes_separators() -> None:
    url = sidra_pam.build_url("1612", "2713", [2022, 2023], "41")
    assert "|" not in url
    assert "[" not in url
    assert "periodos/2022%7C2023" in url
    assert "localidades=N6%5BN3%5B41%5D%5D" in url


def test_sidra_consultas_cover_all_cycles() -> None:
    produtos = {c.produto for c in sidra_pam.CONSULTAS}
    assert {"2713", "2716", "114253", "114254"} <= produtos


def test_bioma_parse_strips_bom_and_validates_columns() -> None:
    bom = chr(0xFEFF)  # BOM do UTF-8, como no arquivo do IBGE
    cabecalho = "Geocódigo;Nome do município;Sigla da UF;Bioma predominante"
    texto = bom + cabecalho + "\n4112009;Jaguariaíva;PR;Cerrado\n"
    df = ibge.parse_bioma(texto)
    assert df.loc[0, "Bioma predominante"] == "Cerrado"
    with pytest.raises(RuntimeError, match="colunas ausentes"):
        ibge.parse_bioma("codigo;bioma\n1;x\n")
