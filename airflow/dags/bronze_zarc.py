"""Bronze do ZARC: tábua de risco da safra de referência (ver docs/adr/0008).

O MAPA atualiza a tábua com frequência (portarias novas); a DAG só baixa se o recurso
mudou no CKAN. Outra safra: conf {"safra": "2026/2027"}.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from airflow.sdk import Asset, Param, dag, get_current_context, task

from ingestion.alerting import DEFAULT_ARGS
from ingestion.config import ASSETS, ZARC_SAFRA_REFERENCIA

ASSET = Asset(name="bronze_zarc", uri=ASSETS["bronze_zarc"])


@dag(
    dag_id="bronze_zarc",
    schedule="@monthly",
    start_date=datetime(2026, 1, 1),
    catchup=False,
    default_args={**DEFAULT_ARGS, "retry_delay": timedelta(minutes=10)},
    params={
        "safra": Param(ZARC_SAFRA_REFERENCIA, type="string", pattern=r"^\d{4}/\d{4}$"),
        "force": Param(False, type="boolean"),
    },
    tags=["agrorisk", "bronze", "zarc"],
)
def bronze_zarc() -> None:
    @task(outlets=[ASSET], execution_timeout=timedelta(minutes=30))
    def ingest() -> dict:
        from dataclasses import asdict

        from ingestion import pipelines_clima as pc

        params = get_current_context()["params"]
        return asdict(pc.ingest_zarc(params["safra"], force=bool(params["force"])))

    ingest()


bronze_zarc()
