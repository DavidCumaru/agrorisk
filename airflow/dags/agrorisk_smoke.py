"""DAG de fumaça da Fase 0: prova que o container enxerga o código, as fontes e o dbt.

Não é agendada (schedule=None); dispare manualmente pela UI depois do `docker compose up`.
"""

from __future__ import annotations

import os
from datetime import datetime

from airflow.providers.standard.operators.bash import BashOperator
from airflow.sdk import dag, task

DBT = os.getenv("DBT_BIN", "dbt")
DBT_DIR = os.getenv("DBT_PROJECT_DIR", "/opt/agrorisk/dbt")


@dag(
    dag_id="agrorisk_smoke",
    schedule=None,
    start_date=datetime(2026, 1, 1),
    catchup=False,
    tags=["agrorisk", "fase-0"],
)
def agrorisk_smoke() -> None:
    @task
    def check_sources_reachable() -> dict[str, int]:
        """Lista os recursos do PSR via CKAN: valida rede, User-Agent e import do pacote."""
        from ingestion.http import make_client
        from ingestion.sources import psr

        with make_client(timeout_s=60) as client:
            resources = psr.list_resources(client)
        return {"psr_resources": len(resources), "psr_csvs": len(psr.csv_resources(resources))}

    dbt_debug = BashOperator(
        task_id="dbt_debug",
        bash_command=f"cd {DBT_DIR} && {DBT} debug --target dev",
    )
    dbt_build = BashOperator(
        task_id="dbt_build",
        bash_command=f"cd {DBT_DIR} && {DBT} build --target dev",
    )

    check_sources_reachable() >> dbt_debug >> dbt_build


agrorisk_smoke()
