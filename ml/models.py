"""Os três modelos comparados (brief): baseline histórico, GLM Tweedie e LightGBM Tweedie.

Todos preveem a TAXA de perda e treinam com peso = IS (exposição). Com perda Tweedie e link
log, isso equivale a modelar a indenização com offset log(IS): é a formulação padrão de
"loss cost" em seguros.
"""

from __future__ import annotations

import lightgbm as lgb
import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, TransformerMixin
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.linear_model import TweedieRegressor
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from ml.data import MONOTONICAS_CRESCENTES, NUMERICAS_REAL

TWEEDIE_POWER = 1.5


class BaselineHistorico:
    """Média histórica de taxa de perda do município × ciclo (safras anteriores), com
    credibilidade (padrão atuarial, Bühlmann simplificado):

        taxa = Z × histórico do município + (1 - Z) × histórico regional
        Z = IS histórica do município / (IS histórica do município + K)

    K = mediana da IS de uma célula no treino: um município com histórico do tamanho de uma
    safra típica recebe Z = 0,5. Regional = mesorregião -> UF -> média do treino.
    Sem credibilidade, um município sem sinistro no passado teria previsão zero, o que a
    deviance Tweedie pune ao extremo (e com razão: zero não é uma taxa de risco crível).
    """

    def fit(self, x: pd.DataFrame, y, sample_weight=None) -> BaselineHistorico:
        w = np.ones(len(y)) if sample_weight is None else np.asarray(sample_weight, float)
        self.media_treino_ = float(np.sum(np.asarray(y) * w) / np.sum(w))
        self.k_ = float(np.median(w))
        return self

    def predict(self, x: pd.DataFrame) -> np.ndarray:
        regional = (
            x["hist_meso_taxa_perda"].fillna(x["hist_uf_taxa_perda"]).fillna(self.media_treino_)
        )
        is_hist = np.expm1(x["log_hist_mun_is"].astype(float))
        z = is_hist / (is_hist + self.k_)
        mun = x["hist_mun_taxa_perda"]
        mistura = z * mun.fillna(0) + (1 - z) * regional
        return np.where(mun.notna(), mistura, regional).astype(float)


def glm_tweedie(
    numericas: list[str], categoricas: list[str], power: float = TWEEDIE_POWER
) -> Pipeline:
    """GLM Tweedie com link log. Interpretável: cada coeficiente é um efeito multiplicativo.
    O clima entra com efeito próprio por ciclo (interação ciclo × variável), porque a mesma
    chuva tem efeito oposto na soja e no trigo."""
    clima = [c for c in numericas if c in NUMERICAS_REAL]
    base = [c for c in numericas if c not in NUMERICAS_REAL]
    num = Pipeline(
        [
            ("winsorizar", _Winsorizador()),
            ("imputar", SimpleImputer(strategy="median", add_indicator=True)),
            ("padronizar", StandardScaler()),
        ]
    )
    transformadores = [
        ("num", num, base),
        ("cat", OneHotEncoder(handle_unknown="ignore", min_frequency=20), categoricas),
    ]
    if clima:
        transformadores.append(("clima_x_ciclo", _InteracaoCiclo(clima), [*clima, "ciclo"]))
    return Pipeline(
        [
            ("prep", ColumnTransformer(transformadores, sparse_threshold=0)),
            ("glm", TweedieRegressor(power=power, link="log", alpha=0.01, max_iter=3000)),
        ]
    )


class _Winsorizador(TransformerMixin, BaseEstimator):
    """Corta cada variável nos percentis 1% e 99% do treino. Com link log, um valor extremo
    numa região nunca vista vira exp() gigante (aconteceu: razão prevista/observada de 1.473
    na validação espacial do GLM pré-safra sem este passo)."""

    def __init__(self, inferior: float = 0.01, superior: float = 0.99) -> None:
        self.inferior = inferior
        self.superior = superior

    def fit(self, x, y=None) -> _Winsorizador:
        z = pd.DataFrame(x).astype(float)
        self.lim_inf_ = z.quantile(self.inferior)
        self.lim_sup_ = z.quantile(self.superior)
        return self

    def transform(self, x) -> pd.DataFrame:
        return pd.DataFrame(x).astype(float).clip(self.lim_inf_, self.lim_sup_, axis=1)


class _InteracaoCiclo(TransformerMixin, BaseEstimator):
    """Padroniza as variáveis de clima e cria uma coluna por (variável × ciclo)."""

    def __init__(self, colunas: list[str] | None = None) -> None:
        self.colunas = colunas

    def fit(self, x: pd.DataFrame, y=None) -> _InteracaoCiclo:
        z = x[self.colunas].astype(float)
        self.lim_ = (z.quantile(0.01), z.quantile(0.99))
        z = z.clip(*self.lim_, axis=1)
        self.mediana_ = z.median()
        self.media_ = z.fillna(self.mediana_).mean()
        self.desvio_ = z.fillna(self.mediana_).std().replace(0, 1)
        self.ciclos_ = sorted(x["ciclo"].astype(str).unique())
        return self

    def transform(self, x: pd.DataFrame) -> np.ndarray:
        z = x[self.colunas].astype(float).clip(*self.lim_, axis=1)
        z = (z.fillna(self.mediana_) - self.media_) / self.desvio_
        ciclo = x["ciclo"].astype(str).to_numpy()
        blocos = [z.to_numpy() * (ciclo == c)[:, None] for c in self.ciclos_]
        return np.hstack(blocos)


def lightgbm_tweedie(
    numericas: list[str],
    categoricas: list[str],
    power: float = TWEEDIE_POWER,
    seed: int = 42,
) -> lgb.LGBMRegressor:
    """Gradient boosting com perda Tweedie e restrições monotônicas nos estressores.
    Regularização forte (folhas pequenas e com muita exposição): com 18 safras, o risco é
    memorizar safras em vez de aprender o efeito do clima. Configuração escolhida só no
    período de seleção (2012-2020), sem olhar o teste final (2021-2023)."""
    colunas = numericas + categoricas
    monotonia = [1 if c in MONOTONICAS_CRESCENTES else 0 for c in colunas]
    return lgb.LGBMRegressor(
        objective="tweedie",
        tweedie_variance_power=power,
        n_estimators=300,
        learning_rate=0.03,
        num_leaves=15,
        min_child_samples=300,
        subsample=0.8,
        subsample_freq=1,
        colsample_bytree=0.6,
        reg_lambda=5.0,
        monotone_constraints=monotonia,
        monotone_constraints_method="advanced",
        random_state=seed,
        verbose=-1,
    )


def lightgbm_quantil(
    numericas: list[str], categoricas: list[str], alpha: float, seed: int = 42
) -> lgb.LGBMRegressor:
    """Regressão quantílica (ex.: alpha=0.9) para o limite superior da taxa de perda."""
    return lgb.LGBMRegressor(
        objective="quantile",
        alpha=alpha,
        n_estimators=300,
        learning_rate=0.03,
        num_leaves=15,
        min_child_samples=300,
        subsample=0.8,
        subsample_freq=1,
        colsample_bytree=0.6,
        reg_lambda=5.0,
        random_state=seed,
        verbose=-1,
    )
