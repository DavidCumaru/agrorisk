"""SPI (Standardized Precipitation Index) de 1 e 3 meses por município. Grão: município × mês.

Por que um modelo Python no dbt: o SPI exige ajustar uma distribuição (gama) por município e
mês do calendário, o que não se expressa bem em SQL. Fica no dbt para ter lineage, testes e
documentação como qualquer outro modelo.

Método (McKee et al., 1993), com a referência 1991-2020:
1. Precipitação acumulada em k meses (k = 1, 3), só com meses completos.
2. Para cada município × mês do calendário, ajusta-se uma gama aos valores > 0 da referência,
   pela aproximação de máxima verossimilhança de Thom (1958), a usual em SPI.
3. Probabilidade mista com zeros: H(x) = q + (1 - q) * G(x), q = fração de meses sem chuva.
4. SPI = Phi^-1(H(x)), a normal padrão inversa. H é limitada a [1e-6, 1 - 1e-6] (|SPI| <= ~4,75).
"""

import numpy as np
import pandas as pd
from scipy import stats

REF_INICIO, REF_FIM = 1991, 2020
MIN_ANOS_REF = 25  # menos que isso, o ajuste não é confiável e o SPI fica NULL


def _thom(positivos: np.ndarray) -> tuple[float, float] | None:
    media = positivos.mean()
    a = np.log(media) - np.log(positivos).mean()
    if not np.isfinite(a) or a <= 0:
        return None
    alpha = (1 + np.sqrt(1 + 4 * a / 3)) / (4 * a)
    return alpha, media / alpha


def _spi(valores: np.ndarray, na_referencia: np.ndarray) -> np.ndarray:
    saida = np.full(valores.shape, np.nan)
    ref = valores[na_referencia & ~np.isnan(valores)]
    if len(ref) < MIN_ANOS_REF:
        return saida
    q = float((ref == 0).mean())
    params = _thom(ref[ref > 0])
    if params is None:
        return saida
    alpha, beta = params
    ok = ~np.isnan(valores)
    h = q + (1 - q) * stats.gamma.cdf(valores[ok], a=alpha, scale=beta)
    saida[ok] = stats.norm.ppf(np.clip(h, 1e-6, 1 - 1e-6))
    return saida


def model(dbt, session):
    dbt.config(materialized="table")
    df = dbt.ref("int_clima__mensal").df()
    df = df.sort_values(["cd_municipio_ibge", "dt_mes"]).reset_index(drop=True)
    df["dt_mes"] = pd.to_datetime(df["dt_mes"])
    # min_periods=3 + NULL em mês incompleto => acumulado só com 3 meses completos seguidos
    df["prec_3m_mm"] = df.groupby("cd_municipio_ibge")["prec_mm"].transform(
        lambda s: s.rolling(3, min_periods=3).sum()
    )
    df["mes"] = df["dt_mes"].dt.month
    na_ref = df["dt_mes"].dt.year.between(REF_INICIO, REF_FIM).to_numpy()

    df["spi_1m"] = np.nan
    df["spi_3m"] = np.nan
    for _, idx in df.groupby(["cd_municipio_ibge", "mes"]).indices.items():
        ref = na_ref[idx]
        df.loc[idx, "spi_1m"] = _spi(df["prec_mm"].to_numpy()[idx], ref)
        df.loc[idx, "spi_3m"] = _spi(df["prec_3m_mm"].to_numpy()[idx], ref)

    df["dt_mes"] = df["dt_mes"].dt.date
    return df[["cd_municipio_ibge", "dt_mes", "prec_mm", "prec_3m_mm", "spi_1m", "spi_3m"]]
