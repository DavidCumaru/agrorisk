"""Bronze das referências pequenas: IPCA, ONI (ENSO) e municípios do IBGE, todo mês.

Carga completa a cada execução: são centenas de linhas, então não compensa ser incremental.
"""

from __future__ import annotations

from datetime import datetime

from airflow.sdk import Asset, dag, task

from ingestion.alerting import DEFAULT_ARGS
from ingestion.config import ASSETS

ASSET_IPCA = Asset(name="bronze_ipca", uri=ASSETS["bronze_ipca"])
ASSET_IBGE = Asset(name="bronze_ibge", uri=ASSETS["bronze_ibge"])
ASSET_ENSO = Asset(name="bronze_enso", uri=ASSETS["bronze_enso"])


@dag(
    dag_id="bronze_referencias",
    schedule="0 6 15 * *",  # dia 15: o IPCA do mês anterior já saiu (por volta do dia 10)
    start_date=datetime(2026, 1, 1),
    catchup=False,
    default_args=DEFAULT_ARGS,
    tags=["agrorisk", "bronze", "ipca", "ibge", "enso"],
)
def bronze_referencias() -> None:
    @task(outlets=[ASSET_IPCA])
    def ipca() -> int:
        from ingestion import pipelines

        return pipelines.ingest_ipca().rows

    @task(outlets=[ASSET_IBGE])
    def ibge_municipios() -> int:
        from ingestion import pipelines

        return sum(r.rows for r in pipelines.ingest_ibge_municipios())

    @task(outlets=[ASSET_ENSO])
    def oni() -> int:
        from ingestion import pipelines_clima as pc

        return pc.ingest_oni().rows

    ipca()
    ibge_municipios()
    oni()


bronze_referencias()
