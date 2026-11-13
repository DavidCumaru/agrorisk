"""Gera tests/fixtures/bronze: amostra pequena e determinística do Bronze real, para o CI.

    uv run python scripts/make_ci_fixtures.py

O Bronze já vem sem PII (nome descartado, documento com hash, coordenada truncada).
Mesmo layout de pastas do Bronze real, então os sources do dbt funcionam sem mudança.
Inclui de propósito uma duplicata de id_proposta, para o CI exercitar a deduplicação.
"""

from __future__ import annotations

import shutil
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "data" / "bronze"
DST = ROOT / "tests" / "fixtures" / "bronze"


def copy_sample(con: duckdb.DuckDBPyConnection, select_sql: str, dest: Path) -> int:
    dest.parent.mkdir(parents=True, exist_ok=True)
    con.execute(f"COPY ({select_sql}) TO '{dest.as_posix()}' (FORMAT parquet, COMPRESSION zstd)")
    return con.execute(f"SELECT count(*) FROM '{dest.as_posix()}'").fetchone()[0]


def main() -> None:
    if DST.exists():
        shutil.rmtree(DST)
    con = duckdb.connect()
    con.execute("SELECT setseed(0.42)")

    # PSR: por partição, ~40 apólices do escopo por cultura + 20 de fora do escopo.
    for part in sorted((SRC / "psr").glob("periodo=*")):
        src = (part / "part.parquet").as_posix()
        sql = f"""
            WITH base AS (SELECT * FROM '{src}'),
            escopo AS (
                SELECT * FROM base
                WHERE SG_UF_PROPRIEDADE IN ('PR', 'SC', 'RS')
                  AND NM_CULTURA_GLOBAL IN ('Soja', 'Milho 1ª safra', 'Milho 2ª safra', 'Trigo')
                QUALIFY row_number() OVER (
                    PARTITION BY NM_CULTURA_GLOBAL ORDER BY hash(ID_PROPOSTA)) <= 40
            ),
            fora AS (
                SELECT * FROM base WHERE SG_UF_PROPRIEDADE NOT IN ('PR', 'SC', 'RS')
                ORDER BY hash(ID_PROPOSTA) LIMIT 20
            ),
            dup AS (SELECT * FROM escopo ORDER BY hash(ID_PROPOSTA) LIMIT 1)
            SELECT * FROM escopo UNION ALL SELECT * FROM fora UNION ALL SELECT * FROM dup
        """
        n = copy_sample(con, sql, DST / "psr" / part.name / "part.parquet")
        print(f"psr {part.name}: {n}")

    # MDCR: algumas partições, ~150 linhas cada, priorizando soja/milho/trigo.
    for sub in ("custeio_municipio_produto", "custeio_uf_produto"):
        parts = sorted((SRC / "mdcr" / sub).glob("uf=*/ano=*"))
        for part in [p for p in parts if p.name in ("ano=2019", "ano=2023")][:4]:
            src = (part / "part.parquet").as_posix()
            sql = f"""
                SELECT * FROM '{src}'
                ORDER BY (nomeProduto IN ('"SOJA"', '"MILHO"', '"TRIGO"')) DESC,
                         hash(_source_url, MesEmissao, nomeProduto, VlCusteio)
                LIMIT 150
            """
            rel = part.relative_to(SRC)
            n = copy_sample(con, sql, DST / rel / "part.parquet")
            print(f"{rel}: {n}")

    # Referências: inteiras (são pequenas).
    for rel in (
        "ipca/sgs_433",
        *[f"ibge/municipios/{p.name}" for p in (SRC / "ibge" / "municipios").glob("uf=*")],
    ):
        n = copy_sample(
            con,
            f"SELECT * FROM '{(SRC / rel / 'part.parquet').as_posix()}'",
            DST / rel / "part.parquet",
        )
        print(f"{rel}: {n}")


if __name__ == "__main__":
    main()
