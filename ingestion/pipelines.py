"""Pipelines Bronze por fonte. As DAGs do Airflow e a CLI (ingestion.run) chamam estas funções.

Cada função é idempotente: rodar de novo regrava a mesma partição com o mesmo conteúdo.
"""

from __future__ import annotations

import logging
from datetime import date
from pathlib import Path

import duckdb
import pandas as pd

from ingestion import config
from ingestion.bronze import Manifest, PartitionResult, utc_now_iso, write_partition
from ingestion.http import local_file_result, make_client
from ingestion.sources import ibge, ipca, mdcr, psr

log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------------------
# PSR
# ---------------------------------------------------------------------------------------

# Minimização de PII na entrada do Bronze (LGPD): o CSV original com nomes fica só em
# data/raw (local, nunca versionado). Ver docs/adr/0005.
PSR_DROP = (
    "NM_SEGURADO", "NR_DOCUMENTO_SEGURADO", "NR_SEG_LAT", "NR_SEG_LONG",
    "NR_DECIMAL_LATITUDE", "NR_DECIMAL_LONGITUDE", "filename",
)  # fmt: skip


def psr_bronze_select(csv_utf8: Path, salt: str) -> str:
    salt_sql = salt.replace("'", "''")
    two_decimals = r"'^-?\d+(,\d{1,2})?'"
    return f"""
        SELECT
            * EXCLUDE ({", ".join(PSR_DROP)}),
            -- documento já vem mascarado (***12345678); o hash com sal permite contar
            -- produtores distintos sem guardar o identificador
            sha256('{salt_sql}' || NR_DOCUMENTO_SEGURADO) AS NR_DOCUMENTO_SEGURADO_HASH,
            -- coordenada truncada em 2 casas (~1 km): suficiente para checar o município
            nullif(regexp_extract(NR_DECIMAL_LATITUDE, {two_decimals}, 0), '')
                AS NR_DECIMAL_LATITUDE_2CASAS,
            nullif(regexp_extract(NR_DECIMAL_LONGITUDE, {two_decimals}, 0), '')
                AS NR_DECIMAL_LONGITUDE_2CASAS,
            row_number() OVER () AS _source_row
        FROM {psr.read_csv_sql(csv_utf8)}
    """


def ingest_psr(force: bool = False, reuse_raw: bool = False) -> list[PartitionResult]:
    """Baixa os CSVs do PSR que mudaram no CKAN e grava uma partição Bronze por período."""
    source_dir = config.BRONZE_DIR / "psr"
    manifest = Manifest(source_dir)
    salt = config.pii_salt()
    results: list[PartitionResult] = []

    with make_client() as client:
        resources = psr.csv_resources(psr.list_resources(client))
        if not resources:
            raise RuntimeError("PSR: nenhum CSV encontrado no CKAN (a fonte mudou?)")
        for res in resources:
            partition = f"periodo={psr.period_from_name(res.name)}"
            dest = source_dir / partition / "part.parquet"
            prev = manifest.get(partition)
            if (
                not force
                and prev
                and dest.exists()
                and prev["extra"].get("source_last_modified") == res.last_modified
            ):
                log.info("PSR %s inalterado no CKAN (%s); pulando", partition, res.last_modified)
                results.append(PartitionResult("psr", partition, str(dest), prev["rows"], True))
                continue

            raw = config.RAW_DIR / "psr" / res.slug
            if reuse_raw and raw.exists():
                dl = local_file_result(raw)
            else:
                dl = psr.download_resource(client, res, config.RAW_DIR)
            if not force and prev and dest.exists() and prev["extra"].get("sha256") == dl.sha256:
                log.info("PSR %s: arquivo idêntico (sha256); pulando conversão", partition)
                results.append(PartitionResult("psr", partition, str(dest), prev["rows"], True))
                continue

            with dl.path.open("rb") as fh:
                fh.seek(-1, 2)
                ends_with_newline = fh.read(1) == b"\n"
            if not ends_with_newline:
                log.warning("PSR %s: arquivo não termina com quebra de linha", res.slug)

            utf8 = psr.transcode_latin1_to_utf8(dl.path, dl.path.parent / "_utf8" / dl.path.name)
            con = duckdb.connect()
            rows = write_partition(
                con,
                psr_bronze_select(utf8, salt),
                dest,
                {
                    "_source": "psr_sisser",
                    "_source_url": res.url,
                    "_resource_name": res.name,
                    "_source_last_modified": res.last_modified,
                    "_file_sha256": dl.sha256,
                    "_extracted_at": utc_now_iso(),
                },
            )
            utf8.unlink()  # cópia de trabalho; o original fica em data/raw para auditoria
            result = PartitionResult(
                "psr",
                partition,
                str(dest),
                rows,
                extra={
                    "sha256": dl.sha256,
                    "source_last_modified": res.last_modified,
                    "ends_with_newline": int(ends_with_newline),
                },
            )
            manifest.record(result)
            results.append(result)
            log.info("PSR %s: %d linhas -> %s", partition, rows, dest)
    return results


# ---------------------------------------------------------------------------------------
# MDCR
# ---------------------------------------------------------------------------------------


def mdcr_partitions(
    ufs: tuple[str, ...] = config.UFS_ESCOPO,
    anos: tuple[int, ...] | None = None,
) -> list[dict[str, str]]:
    anos = anos or tuple(range(config.MDCR_PRIMEIRO_ANO, config.MDCR_ULTIMO_ANO + 1))
    return [{"uf": uf, "ano": str(ano)} for uf in ufs for ano in anos]


def _write_df(df: pd.DataFrame, dest: Path, metadata: dict[str, str | int | None]) -> int:
    con = duckdb.connect()
    con.register("df_in", df)
    return write_partition(con, "SELECT * FROM df_in", dest, metadata)


def ingest_mdcr_partition(uf: str, ano: str) -> PartitionResult:
    """Custeio por município × produto × mês para uma UF e um ano de emissão."""
    cd_estado = mdcr.CD_ESTADO_BCB[uf]
    flt = mdcr.odata_filter_eq(cdEstado=cd_estado, AnoEmissao=ano)
    with make_client() as client:
        fetched = mdcr.fetch_partition(client, mdcr.ENTITY_CUSTEIO_MUNICIPIO, odata_filter=flt)
    df = fetched.df
    prefix = config.UF_CODIGO_IBGE[uf]
    wrong = df[~df["codIbge"].str.startswith(prefix)]
    if not wrong.empty:
        raise RuntimeError(
            f"MDCR {uf}/{ano}: {len(wrong)} linhas com codIbge fora da UF (prefixo {prefix}); "
            f"o mapeamento cdEstado={cd_estado} está errado? Ex.: {wrong['codIbge'].iloc[0]}"
        )
    partition = f"uf={uf}/ano={ano}"
    dest = config.BRONZE_DIR / "mdcr" / "custeio_municipio_produto" / partition / "part.parquet"
    meta = {
        "_source": "mdcr_custeio_municipio_produto",
        "_source_url": fetched.url,
        "_file_sha256": fetched.sha256,
        "_extracted_at": utc_now_iso(),
    }
    rows = _write_df(df, dest, meta)
    result = PartitionResult("mdcr", partition, str(dest), rows, extra={"sha256": fetched.sha256})
    Manifest(config.BRONZE_DIR / "mdcr" / "custeio_municipio_produto").record(result)
    return result


def ingest_mdcr_uf_partition(uf: str, ano: str) -> PartitionResult:
    """Custeio agregado por UF × produto × mês: só para reconciliação dos totais municipais."""
    flt = mdcr.odata_filter_eq(nomeUF=uf, AnoEmissao=ano)
    with make_client() as client:
        fetched = mdcr.fetch_partition(
            client, mdcr.ENTITY_CUSTEIO_UF, odata_filter=flt, columns=mdcr.CUSTEIO_UF_COLUMNS
        )
    partition = f"uf={uf}/ano={ano}"
    dest = config.BRONZE_DIR / "mdcr" / "custeio_uf_produto" / partition / "part.parquet"
    meta = {
        "_source": "mdcr_custeio_regiao_uf_produto",
        "_source_url": fetched.url,
        "_file_sha256": fetched.sha256,
        "_extracted_at": utc_now_iso(),
    }
    rows = _write_df(fetched.df, dest, meta)
    result = PartitionResult("mdcr_uf", partition, str(dest), rows)
    Manifest(config.BRONZE_DIR / "mdcr" / "custeio_uf_produto").record(result)
    return result


# ---------------------------------------------------------------------------------------
# IPCA e IBGE (pequenas, carga completa a cada execução)
# ---------------------------------------------------------------------------------------


def ingest_ipca() -> PartitionResult:
    with make_client(timeout_s=60) as client:
        df = ipca.fetch(client, date.today().strftime("%d/%m/%Y"))
    dest = config.BRONZE_DIR / "ipca" / f"sgs_{ipca.SGS_SERIE_IPCA}" / "part.parquet"
    meta = {
        "_source": f"sgs_{ipca.SGS_SERIE_IPCA}",
        "_source_url": ipca.SGS_URL,
        "_file_sha256": None,
        "_extracted_at": utc_now_iso(),
    }
    rows = _write_df(df, dest, meta)
    result = PartitionResult("ipca", f"sgs_{ipca.SGS_SERIE_IPCA}", str(dest), rows)
    Manifest(config.BRONZE_DIR / "ipca").record(result)
    return result


def ingest_ibge_municipios(ufs: tuple[str, ...] = config.UFS_ESCOPO) -> list[PartitionResult]:
    results = []
    manifest = Manifest(config.BRONZE_DIR / "ibge" / "municipios")
    with make_client(timeout_s=60) as client:
        for uf in ufs:
            codigo = config.UF_CODIGO_IBGE[uf]
            df = ibge.fetch_uf(client, codigo)
            dest = config.BRONZE_DIR / "ibge" / "municipios" / f"uf={uf}" / "part.parquet"
            meta = {
                "_source": "ibge_localidades_municipios",
                "_source_url": ibge.BASE_URL.format(uf=codigo),
                "_file_sha256": None,
                "_extracted_at": utc_now_iso(),
            }
            result = PartitionResult("ibge", f"uf={uf}", str(dest), _write_df(df, dest, meta))
            manifest.record(result)
            results.append(result)
    return results
