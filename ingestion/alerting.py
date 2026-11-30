"""Alerta de falha das DAGs. Sem import do Airflow: recebe o `context` como dict e é testável.

Sempre loga em nível ERROR (aparece nos logs da task e do scheduler). Se
AGRORISK_ALERT_WEBHOOK_URL estiver definida, também faz POST de {"text": ...}, formato
aceito por webhooks de Slack, Teams (conector) e Google Chat.
"""

from __future__ import annotations

import logging
import os
from typing import Any

import httpx

log = logging.getLogger("agrorisk.alert")


def format_failure(context: dict[str, Any]) -> str:
    ti = context.get("ti") or context.get("task_instance")
    dag_id = getattr(ti, "dag_id", None) or context.get("dag_id", "?")
    task_id = getattr(ti, "task_id", None) or "?"
    run_id = getattr(ti, "run_id", None) or context.get("run_id", "?")
    map_index = getattr(ti, "map_index", -1)
    exc = context.get("exception")
    task = f"{task_id}[{map_index}]" if map_index not in (None, -1) else task_id
    return f":red_circle: AgroRisk falhou | dag={dag_id} task={task} run={run_id} | erro={exc!r}"


def enviar_alerta(message: str) -> bool:
    """Loga em ERROR e, se houver webhook configurado, envia. Retorna se o envio ocorreu.
    Usado pelas falhas de DAG e pelo monitoramento do modelo."""
    log.error(message)
    url = os.getenv("AGRORISK_ALERT_WEBHOOK_URL")
    if not url:
        return False
    try:
        httpx.post(url, json={"text": message}, timeout=10).raise_for_status()
    except httpx.HTTPError as exc:  # alerta nunca deve derrubar a task
        log.error("Falha ao enviar alerta para o webhook: %s", exc)
        return False
    return True


def on_failure_callback(context: dict[str, Any]) -> None:
    enviar_alerta(format_failure(context))


DEFAULT_ARGS: dict[str, Any] = {
    "owner": "agrorisk",
    "retries": 2,
    "on_failure_callback": on_failure_callback,
}
