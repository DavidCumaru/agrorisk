"""Scoring de cenários climáticos sobre a carteira de crédito (Fase 5).

Disparada quando a Gold é atualizada (Asset gold_features, publicado por transform_dbt):
  1. ml.score: simula a taxa de perda de cada município × ciclo com o clima de cada safra
     histórica, usando o modelo campeão (bundle exportado do MLflow), num venv próprio com as
     mesmas versões do treino;
  2. dbt build --select tag:score: exposição, perda por cenário (fct_score_risco) e marts.
Outra safra de referência: conf {"safra_referencia": 2026}.
"""

from __future__ import annotations

import os
from datetime import datetime

from airflow.providers.standard.operators.bash import BashOperator
from airflow.sdk import Asset, Param, dag

from ingestion.alerting import DEFAULT_ARGS
from ingestion.config import ASSETS_GOLD

ML_PYTHON = os.getenv("ML_PYTHON", "python")
DBT = os.getenv("DBT_BIN", "dbt")
DBT_DIR = os.getenv("DBT_PROJECT_DIR", "/opt/agrorisk/dbt")
PROJETO = "/opt/agrorisk"
SAFRA = "{{ params.safra_referencia }}"


@dag(
    dag_id="score_risco",
    schedule=[Asset(name="gold_features", uri=ASSETS_GOLD["gold_features"])],
    start_date=datetime(2026, 1, 1),
    catchup=False,
    max_active_runs=1,
    default_args={**DEFAULT_ARGS, "retries": 0},
    params={"safra_referencia": Param(2025, type="integer", minimum=2013)},
    tags=["agrorisk", "ml", "score", "cenarios"],
)
def score_risco() -> None:
    simular = BashOperator(
        task_id="simular_cenarios",
        bash_command=f"cd {PROJETO} && {ML_PYTHON} -m ml.score --safra-referencia {SAFRA}",
    )
    agregar = BashOperator(
        task_id="dbt_build_score",
        bash_command=(
            f"cd {DBT_DIR} && {DBT} build --select tag:score assert_score_reconcilia_credito "
            f"--vars '{{safra_referencia: {SAFRA}}}'"
        ),
        outlets=[Asset(name="gold_score", uri=ASSETS_GOLD["gold_score"])],
    )
    simular >> agregar


score_risco()
