"""Bronze do clima: malha municipal (pontos) -> NASA POWER diário por município.

- Mensal: a POWER tem latência de poucos dias; a série inteira de um município sai em ~2 s,
  então a carga regrava 1991 -> hoje-7d (simples e idempotente) com 4 requisições em paralelo.
- A malha (pontos de consulta) roda antes; quase nunca muda, mas é barata.
- Reprocessar tudo: conf {"force": true}.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from airflow.sdk import Asset, Param, dag, get_current_context, task

from ingestion.alerting import DEFAULT_ARGS
from ingestion.config import ASSETS

ASSET_CLIMA = Asset(name="bronze_clima", uri=ASSETS["bronze_clima"])
ASSET_IBGE = Asset(name="bronze_ibge", uri=ASSETS["bronze_ibge"])


@dag(
    dag_id="bronze_clima",
    schedule="0 7 10 * *",  # dia 10 de cada mês
    start_date=datetime(2026, 1, 1),
    catchup=False,
    max_active_runs=1,
    default_args={**DEFAULT_ARGS, "retry_delay": timedelta(minutes=10)},
    params={"force": Param(False, type="boolean")},
    tags=["agrorisk", "bronze", "clima"],
)
def bronze_clima() -> None:
    @task(outlets=[ASSET_IBGE])
    def malha() -> int:
        from ingestion import pipelines_clima as pc

        return sum(r.rows for r in pc.ingest_ibge_malha())

    @task(outlets=[ASSET_CLIMA], execution_timeout=timedelta(hours=2))
    def power() -> dict[str, int]:
        from ingestion import pipelines_clima as pc

        force = bool(get_current_context()["params"]["force"])
        rs = pc.ingest_power(force=force)
        return {"municipios": len(rs), "linhas": sum(r.rows for r in rs)}

    malha() >> power()


bronze_clima()
