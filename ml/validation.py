"""Esquemas de validação. Nunca split aleatório: células da mesma safra compartilham o mesmo
choque climático, e um split aleatório deixaria o modelo "ver" a safra que está prevendo.

- temporal: janela expansível. Para cada safra t de teste, treina com todas as safras < t.
  Reproduz o uso real: prever a próxima safra com o que se sabe até a anterior.
- espacial: blocos de mesorregião (GroupKFold). Mede a generalização para regiões não vistas;
  com 182 células de clima para 1.191 municípios, vizinhos são quase duplicatas e um split
  por município superestimaria o desempenho.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass

import numpy as np
import pandas as pd
from sklearn.model_selection import GroupKFold


@dataclass(frozen=True)
class Dobra:
    nome: str
    treino: np.ndarray
    teste: np.ndarray


def dobras_temporais(df: pd.DataFrame, primeira_safra_teste: int = 2012) -> Iterator[Dobra]:
    safras = sorted(s for s in df["safra_inicio"].unique() if s >= primeira_safra_teste)
    for t in safras:
        treino = np.flatnonzero(df["safra_inicio"].to_numpy() < t)
        teste = np.flatnonzero(df["safra_inicio"].to_numpy() == t)
        if len(treino) and len(teste):
            yield Dobra(f"safra_{t}", treino, teste)


def dobras_espaciais(df: pd.DataFrame, grupo: str, n_dobras: int = 5) -> Iterator[Dobra]:
    gkf = GroupKFold(n_splits=n_dobras)
    for i, (treino, teste) in enumerate(gkf.split(df, groups=df[grupo].astype(str))):
        yield Dobra(f"bloco_{i}", treino, teste)
