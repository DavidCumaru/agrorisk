from __future__ import annotations

import duckdb

from ingestion.profiling import profile_table, profiles_to_markdown


def test_profile_counts_sentinels_and_hides_sensitive_values() -> None:
    con = duckdb.connect()
    con.execute(
        "CREATE TABLE t AS SELECT * FROM (VALUES "
        "('1.234,56', '01/02/2023', 'Fulano'), ('-', '31/12/2023', 'Ciclano'), "
        "('', NULL, 'Beltrano'), (NULL, 'x', 'Fulano')) v(valor, data, nome)"
    )
    profiles = {p.name: p for p in profile_table(con, "t", hide_values=frozenset({"nome"}))}

    valor = profiles["valor"]
    assert (valor.n_null, valor.n_empty, valor.n_dash, valor.n_numeric_br) == (1, 1, 1, 1)
    assert profiles["data"].n_date_br == 2
    assert "Fulano" not in profiles_to_markdown(list(profiles.values()))
