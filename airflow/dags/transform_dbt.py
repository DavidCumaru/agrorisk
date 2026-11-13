"""Transformação dbt (Silver e Gold), disparada quando qualquer fonte Bronze é atualizada.

Agendamento por Assets do Airflow 3: não há horário fixo; a DAG roda depois que bronze_psr,
bronze_mdcr ou bronze_referencias publicam dados novos. Ordem:
  freshness (só alerta) -> seed -> build (modelos + testes; falha de teste derruba a DAG).
max_active_runs=1: o DuckDB aceita um único escritor (docs/adr/0001).
"""

from __future__ import annotations

import os
from datetime import datetime
from functools import reduce
from operator import or_

from airflow.providers.standard.operators.bash import BashOperator
from airflow.sdk import Asset, dag

from ingestion.alerting import DEFAULT_ARGS
from ingestion.config import ASSETS, ASSETS_GOLD

DBT = os.getenv("DBT_BIN", "dbt")
DBT_DIR = os.getenv("DBT_PROJECT_DIR", "/opt/agrorisk/dbt")
CD = f"cd {DBT_DIR} && "

ASSETS_BRONZE = [Asset(name=name, uri=uri) for name, uri in ASSETS.items()]
ASSET_FEATURES = Asset(name="gold_features", uri=ASSETS_GOLD["gold_features"])


@dag(
    dag_id="transform_dbt",
    schedule=reduce(or_, ASSETS_BRONZE),  # qualquer fonte Bronze atualizada dispara
    start_date=datetime(2026, 1, 1),
    catchup=False,
    max_active_runs=1,
    default_args={**DEFAULT_ARGS, "retries": 0},  # teste que falha não é transitório
    tags=["agrorisk", "dbt", "silver", "gold"],
)
def transform_dbt() -> None:
    freshness = BashOperator(
        task_id="dbt_source_freshness",
        # freshness só avisa: fonte atrasada não deve impedir a transformação do que chegou
        bash_command=CD + f"{DBT} source freshness || echo 'freshness com alerta'",
    )
    seed = BashOperator(task_id="dbt_seed", bash_command=CD + f"{DBT} seed")
    build = BashOperator(
        task_id="dbt_build",
        bash_command=CD + f"{DBT} build --exclude resource_type:seed",
        outlets=[ASSET_FEATURES],  # dispara o scoring de cenários
    )

    freshness >> seed >> build


transform_dbt()
