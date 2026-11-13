"""Bronze MDCR/SICOR: custeio por município × produto × mês, uma task por partição UF × ano.

- Execução mensal (incremental): ano corrente e anterior, porque o BCB revisa meses recentes.
- Backfill: disparar com conf {"anos": [2013, 2014, ..., 2026]} (ou um subconjunto).
- Cada partição grava o detalhe municipal e o agregado por UF (para a reconciliação no dbt).
- No máximo 2 partições simultâneas: a API Olinda é compartilhada e instável (docs/adr/0004).
"""

from __future__ import annotations

from datetime import datetime, timedelta

from airflow.sdk import Asset, Param, dag, get_current_context, task

from ingestion.alerting import DEFAULT_ARGS
from ingestion.config import ASSETS, UFS_ESCOPO

ASSET = Asset(name="bronze_mdcr", uri=ASSETS["bronze_mdcr"])


@dag(
    dag_id="bronze_mdcr",
    schedule="@monthly",
    start_date=datetime(2026, 1, 1),
    catchup=False,
    default_args={**DEFAULT_ARGS, "retries": 3, "retry_delay": timedelta(minutes=5)},
    params={
        "ufs": Param(list(UFS_ESCOPO), type="array"),
        "anos": Param(None, type=["null", "array"], description="vazio = ano corrente e anterior"),
    },
    tags=["agrorisk", "bronze", "mdcr"],
)
def bronze_mdcr() -> None:
    @task
    def particoes() -> list[dict[str, str]]:
        from ingestion import config, pipelines

        params = get_current_context()["params"]
        anos = params.get("anos") or [config.MDCR_ULTIMO_ANO - 1, config.MDCR_ULTIMO_ANO]
        return pipelines.mdcr_partitions(tuple(params["ufs"]), tuple(int(a) for a in anos))

    @task(max_active_tis_per_dag=2, execution_timeout=timedelta(minutes=30))
    def municipal(part: dict[str, str]) -> dict:
        from dataclasses import asdict

        from ingestion import pipelines

        return asdict(pipelines.ingest_mdcr_partition(**part))

    @task(max_active_tis_per_dag=2, execution_timeout=timedelta(minutes=30))
    def estadual(part: dict[str, str]) -> dict:
        from dataclasses import asdict

        from ingestion import pipelines

        return asdict(pipelines.ingest_mdcr_uf_partition(**part))

    @task(outlets=[ASSET])
    def resumo(municipais: list[dict], estaduais: list[dict]) -> dict[str, int]:
        return {
            "particoes": len(municipais),
            "linhas_municipais": sum(r["rows"] for r in municipais),
            "linhas_estaduais": sum(r["rows"] for r in estaduais),
        }

    parts = particoes()
    resumo(municipal.expand(part=parts), estadual.expand(part=parts))


bronze_mdcr()
