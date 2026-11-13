"""Pipelines Bronze da Fase 2: malha municipal, clima (NASA POWER), ENSO (ONI) e ZARC.

Mesmo contrato das demais (ingestion.pipelines): idempotentes, Parquet por partição,
campos de negócio como texto e metadados de ingestão.
"""

from __future__ import annotations

import json
import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, timedelta

import duckdb

from ingestion import config
from ingestion.bronze import Manifest, PartitionResult, utc_now_iso, write_partition
from ingestion.http import make_client
from ingestion.pipelines import _write_df
from ingestion.sources import ibge, oni, power, zarc

log = logging.getLogger(__name__)


def ingest_ibge_malha(ufs: tuple[str, ...] = config.UFS_ESCOPO) -> list[PartitionResult]:
    """GeoJSON bruto em data/raw; no Bronze, o ponto de consulta do clima por município.

    O ponto é derivado já na ingestão porque é pré-requisito da coleta de clima (a POWER
    é consultada por coordenada). O polígono vai junto (WKT) para auditoria e uso futuro.
    """
    results = []
    manifest = Manifest(config.BRONZE_DIR / "ibge" / "malha_municipios")
    with make_client(timeout_s=120) as client:
        for uf in ufs:
            codigo = config.UF_CODIGO_IBGE[uf]
            geojson = ibge.fetch_malha(client, codigo)
            raw = config.RAW_DIR / "ibge" / f"malha_{uf}.geojson"
            raw.parent.mkdir(parents=True, exist_ok=True)
            raw.write_text(json.dumps(geojson), encoding="utf-8")
            df = ibge.pontos_representativos(geojson)
            dest = config.BRONZE_DIR / "ibge" / "malha_municipios" / f"uf={uf}" / "part.parquet"
            meta = {
                "_source": "ibge_malhas_v3",
                "_source_url": ibge.MALHA_URL.format(uf=codigo),
                "_file_sha256": None,
                "_extracted_at": utc_now_iso(),
            }
            rows = _write_df(df, dest, meta)
            result = PartitionResult("ibge_malha", f"uf={uf}", str(dest), rows)
            manifest.record(result)
            results.append(result)
    return results


def pontos_clima(ufs: tuple[str, ...] = config.UFS_ESCOPO) -> list[dict[str, str]]:
    glob = (config.BRONZE_DIR / "ibge" / "malha_municipios" / "*" / "part.parquet").as_posix()
    try:
        rows = duckdb.sql(
            f"SELECT codarea, ponto_lat, ponto_lon, uf FROM read_parquet('{glob}', "
            "hive_partitioning = true) ORDER BY codarea"
        ).fetchall()
    except duckdb.IOException as exc:
        raise RuntimeError(
            "Sem pontos de municípios: rode `ingestion.run ibge_malha` antes"
        ) from exc
    return [{"codarea": c, "lat": la, "lon": lo, "uf": uf} for c, la, lo, uf in rows if uf in ufs]


def ingest_power_municipio(ponto: dict[str, str], start: str, end: str) -> PartitionResult:
    lat, lon = float(ponto["lat"]), float(ponto["lon"])
    with make_client(timeout_s=180) as client:
        df = power.fetch(client, lat, lon, start, end)
    partition = f"uf={ponto['uf']}/cd_municipio={ponto['codarea']}"
    dest = config.BRONZE_DIR / "clima" / "power_diario" / partition / "part.parquet"
    meta = {
        "_source": "nasa_power_daily_point",
        "_source_url": power.build_url(lat, lon, start, end),
        "_file_sha256": None,
        "_ponto_lat": ponto["lat"],
        "_ponto_lon": ponto["lon"],
        "_extracted_at": utc_now_iso(),
    }
    rows = _write_df(df, dest, meta)
    return PartitionResult("power", partition, str(dest), rows, extra={"start": start, "end": end})


def ingest_power(
    ufs: tuple[str, ...] = config.UFS_ESCOPO,
    *,
    start: str = config.CLIMA_INICIO,
    end: str | None = None,
    force: bool = False,
    workers: int = 4,
    limite: int | None = None,
) -> list[PartitionResult]:
    """Clima diário de cada município (ponto representativo), de 1991 até ~7 dias atrás.

    Retomável: pula municípios cujo manifesto já cobre o mesmo intervalo (salvo force).
    Paralelismo moderado (4) para não abusar de uma API pública.
    """
    end = end or (date.today() - timedelta(days=7)).strftime("%Y%m%d")
    manifest = Manifest(config.BRONZE_DIR / "clima" / "power_diario")
    pendentes = []
    for p in pontos_clima(ufs):
        part = f"uf={p['uf']}/cd_municipio={p['codarea']}"
        prev = manifest.get(part)
        dest = config.BRONZE_DIR / "clima" / "power_diario" / part / "part.parquet"
        if not force and prev and dest.exists() and prev["extra"].get("end") == end:
            continue
        pendentes.append(p)
    pendentes = pendentes[:limite] if limite else pendentes
    log.info("POWER: %d municípios a baixar (%s a %s)", len(pendentes), start, end)

    results: list[PartitionResult] = []
    falhas: list[str] = []
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(ingest_power_municipio, p, start, end): p for p in pendentes}
        for i, fut in enumerate(as_completed(futures), 1):
            p = futures[fut]
            try:
                r = fut.result()
                manifest.record(r)  # só a thread principal escreve o manifesto
                results.append(r)
            except Exception as exc:  # segue com os demais; falha no fim com a lista
                log.error("POWER %s falhou: %s", p["codarea"], exc)
                falhas.append(p["codarea"])
            if i % 50 == 0:
                log.info("POWER: %d/%d concluídos", i, len(pendentes))
    if falhas:
        raise RuntimeError(f"POWER: {len(falhas)} municípios falharam: {falhas[:20]}")
    return results


def ingest_oni() -> PartitionResult:
    with make_client(timeout_s=60) as client:
        df = oni.fetch(client)
    dest = config.BRONZE_DIR / "enso" / "oni" / "part.parquet"
    meta = {
        "_source": "noaa_cpc_oni",
        "_source_url": oni.URL,
        "_file_sha256": None,
        "_extracted_at": utc_now_iso(),
    }
    result = PartitionResult("oni", "oni", str(dest), _write_df(df, dest, meta))
    Manifest(config.BRONZE_DIR / "enso").record(result)
    return result


def ingest_zarc(safra: str = config.ZARC_SAFRA_REFERENCIA, force: bool = False) -> PartitionResult:
    """Tábua de risco do ZARC de uma safra (Brasil inteiro, como veio)."""
    partition = f"safra={safra.replace('/', '_')}"
    dest = config.BRONZE_DIR / "zarc" / "tabua_risco" / partition / "part.parquet"
    manifest = Manifest(config.BRONZE_DIR / "zarc" / "tabua_risco")
    with make_client() as client:
        res = zarc.resource_for_safra(zarc.list_resources(client), safra)
        prev = manifest.get(partition)
        unchanged = prev and prev["extra"].get("source_last_modified") == res.last_modified
        if not force and unchanged and dest.exists():
            log.info("ZARC %s inalterado no CKAN; pulando", safra)
            return PartitionResult("zarc", partition, str(dest), prev["rows"], True)
        dl = zarc.download(client, res, config.RAW_DIR)
    rows = write_partition(
        duckdb.connect(),
        f"SELECT * FROM {zarc.read_csv_sql(dl.path)}",
        dest,
        {
            "_source": "zarc_tabua_risco",
            "_source_url": res.url,
            "_resource_name": res.name,
            "_source_last_modified": res.last_modified,
            "_file_sha256": dl.sha256,
            "_extracted_at": utc_now_iso(),
        },
    )
    extra = {"sha256": dl.sha256, "source_last_modified": res.last_modified}
    result = PartitionResult("zarc", partition, str(dest), rows, extra=extra)
    manifest.record(result)
    return result
