"""Carga do mart_features_risco e definição dos conjuntos de features.

Duas versões de modelo, com usos diferentes (brief):
- PRE_SAFRA: só informação disponível antes do plantio. É o modelo para decisão de crédito.
- CLIMA: PRE_SAFRA + clima realizado da safra. Explica mecanismos e alimenta os cenários.
"""

from __future__ import annotations

import os
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = Path(os.getenv("AGRORISK_DATA_DIR", ROOT / "data"))
DB_PATH = Path(os.getenv("AGRORISK_DUCKDB_PATH", DATA_DIR / "warehouse" / "agrorisk.duckdb"))

ALVO = "taxa_perda"
PESO = "is_total"  # exposição: o modelo prevê a taxa e cada célula pesa pela IS
CHAVES = ["cd_municipio_ibge", "ciclo", "safra_inicio"]
GRUPO_ESPACIAL = "cd_mesorregiao"

CATEGORICAS_PRE = ["ciclo", "uf", "bioma", "fase_enso_pre_plantio"]
NUMERICAS_PRE = [
    "hist_combinado_taxa_perda",
    "hist_mun_frequencia",
    "log_hist_mun_is",
    "hist_mun_safras_com_apolice",
    "hist_meso_taxa_perda",
    "hist_uf_taxa_perda",
    "zarc_decendios_risco20",
    "oni_pre_plantio",
    "penetracao_seguro_area",
    "rend_media_10a_kg_ha",
    "rend_tendencia_kg_ha_ano",
    "rend_cv_residual_10a",
    "log_area_plantada",
    "area_km2_aprox",
]
CATEGORICAS_REAL = ["fase_enso_safra"]
NUMERICAS_REAL = [
    "oni_trimestre_plantio",
    "prec_ciclo_anomalia_pct",
    "prec_estabelecimento_mm",
    "prec_reprodutivo_anomalia_pct",
    "prec_colheita_anomalia_pct",
    "dias_chuva_forte_colheita",
    "max_dias_secos_ciclo",
    "max_dias_secos_reprodutivo",
    "dias_tmax32_florescimento",
    "tmax_media_florescimento",
    "dias_geada_reprodutivo",
    "dias_geada_ciclo",
    "tmin_minima_ciclo",
    "rad_media_ciclo_mj_m2",
    "spi1_florescimento",
    "spi3_fim_enchimento",
]

# Estressores com efeito fisicamente não negativo sobre a perda em qualquer cultura:
# restrição monotônica crescente no LightGBM (o modelo não pode "aprender" que mais calor
# no florescimento reduz a perda por acaso de amostra).
MONOTONICAS_CRESCENTES = [
    "dias_tmax32_florescimento",
    "max_dias_secos_reprodutivo",
    "dias_geada_reprodutivo",
]


# Variáveis com UM valor por safra (ENSO). Num modelo de árvores elas viram identificador do
# ano: o LightGBM aprende "a safra com ONI = -0,91 foi ruim" em vez do efeito do clima
# (verificado: sem elas, deviance 1,11 -> 0,90 no período de seleção). No GLM ficam, porque
# um coeficiente linear não consegue memorizar anos.
ANUAIS = ["oni_pre_plantio", "oni_trimestre_plantio", "fase_enso_pre_plantio", "fase_enso_safra"]


def conjunto(versao: str) -> tuple[list[str], list[str]]:
    """(numéricas, categóricas) de cada versão do modelo."""
    if versao == "pre_safra":
        return NUMERICAS_PRE, CATEGORICAS_PRE
    if versao == "clima":
        return NUMERICAS_PRE + NUMERICAS_REAL, CATEGORICAS_PRE + CATEGORICAS_REAL
    raise ValueError(f"versão desconhecida: {versao}")


def conjunto_arvores(versao: str) -> tuple[list[str], list[str]]:
    """Mesmo conjunto, sem as variáveis anuais (ver ANUAIS)."""
    num, cat = conjunto(versao)
    return [c for c in num if c not in ANUAIS], [c for c in cat if c not in ANUAIS]


def preparar(df: pd.DataFrame) -> pd.DataFrame:
    """Features derivadas, sem olhar o alvo (aplicável a treino e scoring)."""
    df = df.copy()
    # histórico com fallback hierárquico município -> mesorregião -> UF (todos só do passado)
    df["hist_combinado_taxa_perda"] = (
        df["hist_mun_taxa_perda"]
        .fillna(df["hist_meso_taxa_perda"])
        .fillna(df["hist_uf_taxa_perda"])
    )
    df["log_hist_mun_is"] = np.log1p(df["hist_mun_is"].astype(float))
    df["log_area_plantada"] = np.log1p(df["area_plantada_ultimo_ano_ha"].astype(float))
    for c in CATEGORICAS_PRE + CATEGORICAS_REAL:
        df[c] = df[c].astype("category")
    return df


def carregar(somente_treino: bool = True, db_path: Path = DB_PATH) -> pd.DataFrame:
    """Lê o mart. somente_treino=True mantém só células com alvo maduro (flag_alvo_maduro)."""
    filtro = "where flag_alvo_maduro" if somente_treino else ""
    con = duckdb.connect(str(db_path), read_only=True)
    try:
        df = con.sql(f"select * from gold.mart_features_risco {filtro}").df()
    finally:
        con.close()
    return preparar(df)
