"""Bronze PSR/SISSER: verifica o CKAN do MAPA toda semana e só baixa o que mudou.

Idempotente: se o `last_modified` do recurso no CKAN não mudou, nada é baixado nem regravado.
Reprocessar à força: disparar com conf {"force": true}.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from airflow.sdk import Asset, Param, dag, get_current_context, task

from ingestion.alerting import DEFAULT_ARGS
from ingestion.config import ASSETS

ASSET = Asset(name="bronze_psr", uri=ASSETS["bronze_psr"])


@dag(
    dag_id="bronze_psr",
    schedule="@weekly",
    start_date=datetime(2026, 1, 1),
    catchup=False,
    default_args={**DEFAULT_ARGS, "retry_delay": timedelta(minutes=10)},
    params={"force": Param(False, type="boolean")},
    tags=["agrorisk", "bronze", "psr"],
)
def bronze_psr() -> None:
    @task(outlets=[ASSET], execution_timeout=timedelta(hours=1))
    def ingest() -> list[dict]:
        from dataclasses import asdict

        from ingestion import pipelines

        force = bool(get_current_context()["params"]["force"])
        return [asdict(r) for r in pipelines.ingest_psr(force=force)]

    ingest()


bronze_psr()
