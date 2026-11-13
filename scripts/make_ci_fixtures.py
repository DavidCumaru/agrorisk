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
    for pasta in (DST, ROOT / "tests" / "fixtures" / "ml"):
        if pasta.exists():
            shutil.rmtree(pasta)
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

    fase2(con)


# Municípios da amostra da Fase 2: dois do PR (todos os 4 ciclos zoneados, inclusive milho 2ª)
# e um do RS (trigo). Série de clima inteira: SPI e climatologia precisam de 1991-2020.
MUNICIPIOS_FASE2 = ("4104808", "4127700", "4306106")  # Cascavel, Toledo, Cruz Alta


def fase2(con: duckdb.DuckDBPyConnection) -> None:
    lista = ", ".join(f"'{m}'" for m in MUNICIPIOS_FASE2)
    for part in sorted((SRC / "clima" / "power_diario").glob("uf=*/cd_municipio=*")):
        if part.name.split("=")[1] in MUNICIPIOS_FASE2:
            rel = part.relative_to(SRC)
            src = (part / "part.parquet").as_posix()
            n = copy_sample(con, f"SELECT * FROM '{src}'", DST / rel / "part.parquet")
            print(f"{rel}: {n}")
    for uf_dir in sorted((SRC / "ibge" / "malha_municipios").glob("uf=*")):
        src = (uf_dir / "part.parquet").as_posix()
        rel = uf_dir.relative_to(SRC)
        n = copy_sample(
            con,
            f"SELECT * FROM '{src}' WHERE codarea IN ({lista})",
            DST / rel / "part.parquet",
        )
        print(f"{rel}: {n}")
    n = copy_sample(
        con,
        f"SELECT * FROM '{(SRC / 'enso' / 'oni' / 'part.parquet').as_posix()}'",
        DST / "enso" / "oni" / "part.parquet",
    )
    print(f"enso/oni: {n}")
    for safra_dir in sorted((SRC / "zarc" / "tabua_risco").glob("safra=*")):
        src = (safra_dir / "part.parquet").as_posix()
        rel = safra_dir.relative_to(SRC)
        n = copy_sample(
            con,
            f"SELECT * FROM '{src}' WHERE geocodigo IN ({lista})",
            DST / rel / "part.parquet",
        )
        print(f"{rel}: {n}")
    fase3(con, lista)
    fase5(con, lista)


def fase3(con: duckdb.DuckDBPyConnection, lista: str) -> None:
    """PAM só dos municípios da amostra; bioma do escopo inteiro (a dim_municipio exige)."""
    for part in sorted((SRC / "pam").glob("tabela=*/produto=*/uf=*")):
        src = (part / "part.parquet").as_posix()
        rel = part.relative_to(SRC)
        n = copy_sample(
            con,
            f"SELECT * FROM '{src}' WHERE cd_municipio IN ({lista})",
            DST / rel / "part.parquet",
        )
        print(f"{rel}: {n}")
    src = (SRC / "ibge" / "bioma" / "part.parquet").as_posix()
    n = copy_sample(
        con,
        f"SELECT * FROM '{src}' WHERE \"Sigla da UF\" IN ('PR', 'SC', 'RS')",
        DST / "ibge" / "bioma" / "part.parquet",
    )
    print(f"ibge/bioma: {n}")


def fase5(con: duckdb.DuckDBPyConnection, lista: str) -> None:
    """Crédito da safra de referência (anos de emissão 2025 e 2026) e a simulação de cenários
    dos municípios da amostra: o CI exercita a cadeia exposição -> cenários."""
    for part in sorted((SRC / "mdcr" / "custeio_municipio_produto").glob("uf=*/ano=*")):
        if part.name not in ("ano=2025", "ano=2026"):
            continue
        src = (part / "part.parquet").as_posix()
        rel = part.relative_to(SRC)
        n = copy_sample(
            con, f"SELECT * FROM '{src}' WHERE codIbge IN ({lista})", DST / rel / "part.parquet"
        )
        print(f"{rel}: {n}")
    sim = ROOT / "data" / "ml" / "score_simulacao"
    for part in sorted(sim.glob("safra_ref=*")):
        src = (part / "part.parquet").as_posix()
        destino = (
            ROOT / "tests" / "fixtures" / "ml" / "score_simulacao" / part.name / "part.parquet"
        )
        n = copy_sample(con, f"SELECT * FROM '{src}' WHERE cd_municipio_ibge IN ({lista})", destino)
        print(f"ml/score_simulacao/{part.name}: {n}")


if __name__ == "__main__":
    main()
