"""MLflow local: backend SQLite (habilita o Model Registry) e artefatos em mlruns/."""

from __future__ import annotations

import os

import mlflow

from ml.data import ROOT

EXPERIMENTO = "agrorisk-taxa-perda"


def configurar() -> None:
    uri = os.getenv("MLFLOW_TRACKING_URI", f"sqlite:///{(ROOT / 'mlflow.db').as_posix()}")
    mlflow.set_tracking_uri(uri)
    if mlflow.get_experiment_by_name(EXPERIMENTO) is None:
        mlflow.create_experiment(EXPERIMENTO, artifact_location=(ROOT / "mlruns").as_uri())
    mlflow.set_experiment(EXPERIMENTO)
