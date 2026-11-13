"""Bronze das variáveis estruturais do município: PAM (IBGE/SIDRA) e bioma (IBGE).

Anual na prática: a PAM do ano y sai por volta de setembro de y+1. A DAG roda todo mês em
outubro e novembro (janela de publicação) e é idempotente, com carga completa (3 min).
"""

from __future__ import annotations

from datetime import datetime, timedelta

from airflow.sdk import Asset, dag, task

from ingestion.alerting import DEFAULT_ARGS
from ingestion.config import ASSETS

ASSET_PAM = Asset(name="bronze_pam", uri=ASSETS["bronze_pam"])
ASSET_IBGE = Asset(name="bronze_ibge", uri=ASSETS["bronze_ibge"])


@dag(
    dag_id="bronze_estrutura",
    schedule="0 8 1 10,11 *",  # 1º de outubro e de novembro
    start_date=datetime(2026, 1, 1),
    catchup=False,
    default_args={**DEFAULT_ARGS, "retry_delay": timedelta(minutes=15)},
    tags=["agrorisk", "bronze", "pam", "ibge"],
)
def bronze_estrutura() -> None:
    @task(outlets=[ASSET_PAM], execution_timeout=timedelta(minutes=30))
    def pam() -> int:
        from ingestion import pipelines_estrutura as pe

        return sum(r.rows for r in pe.ingest_pam())

    @task(outlets=[ASSET_IBGE])
    def bioma() -> int:
        from ingestion import pipelines_estrutura as pe

        return pe.ingest_bioma().rows

    pam()
    bioma()


bronze_estrutura()
