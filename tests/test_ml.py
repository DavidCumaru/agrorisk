from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from ml import metrics, models, score
from ml.validation import dobras_espaciais, dobras_temporais


def _df(n_safras: int = 8, por_safra: int = 30) -> pd.DataFrame:
    rng = np.random.default_rng(0)
    linhas = []
    for s in range(2006, 2006 + n_safras):
        for i in range(por_safra):
            linhas.append({"safra_inicio": s, "cd_mesorregiao": f"m{i % 6}", "x": rng.normal()})
    return pd.DataFrame(linhas)


def test_temporal_split_never_trains_on_the_test_season_or_later() -> None:
    df = _df()
    dobras = list(dobras_temporais(df, primeira_safra_teste=2010))
    assert [d.nome for d in dobras] == ["safra_2010", "safra_2011", "safra_2012", "safra_2013"]
    for d in dobras:
        t = int(d.nome.split("_")[1])
        assert df.iloc[d.treino]["safra_inicio"].max() < t
        assert set(df.iloc[d.teste]["safra_inicio"]) == {t}


def test_spatial_split_keeps_regions_disjoint() -> None:
    df = _df()
    for d in dobras_espaciais(df, "cd_mesorregiao", n_dobras=3):
        treino = set(df.iloc[d.treino]["cd_mesorregiao"])
        teste = set(df.iloc[d.teste]["cd_mesorregiao"])
        assert treino.isdisjoint(teste)


def test_gini_perfect_ranking_is_one_and_inverse_is_negative() -> None:
    y = np.array([0.0, 0.0, 0.1, 0.5, 0.9])
    w = np.ones(5)
    assert metrics.gini_normalizado(y, y, w) == pytest.approx(1.0)
    assert metrics.gini_normalizado(y, -y, w) < 0


def test_deviance_is_zero_for_perfect_prediction_and_weighted() -> None:
    y = np.array([0.2, 0.4])
    assert metrics.deviance_tweedie(y, y, np.ones(2)) == pytest.approx(0.0, abs=1e-12)
    ruim = np.array([0.4, 0.4])
    # erro só na 1ª célula: pesar mais a 1ª aumenta a deviance
    assert metrics.deviance_tweedie(y, ruim, [10, 1]) > metrics.deviance_tweedie(y, ruim, [1, 10])


def test_ratio_and_lift() -> None:
    y = np.array([0.0] * 9 + [1.0])
    w = np.ones(10)
    assert metrics.razao_prevista_observada(y, np.full(10, 0.1), w) == pytest.approx(1.0)
    assert metrics.lift_decil_superior(y, y, w) == pytest.approx(10.0)


def test_baseline_credibility_blends_municipal_and_regional_history() -> None:
    # treino com IS 100 e 300 -> K (mediana) = 200; média do treino = (0*100 + 0.4*300)/400 = 0.3
    m = models.BaselineHistorico().fit(None, np.array([0.0, 0.4]), sample_weight=[100, 300])
    x = pd.DataFrame(
        {
            "hist_mun_taxa_perda": [0.0, 0.10, np.nan, np.nan],
            "log_hist_mun_is": np.log1p([200.0, 600.0, 0.0, 0.0]),
            "hist_meso_taxa_perda": [0.08, 0.02, 0.05, np.nan],
            "hist_uf_taxa_perda": [0.04, 0.04, 0.04, np.nan],
        }
    )
    pred = m.predict(x)
    # Z = 200/(200+200) = 0,5 -> 0,5*0 + 0,5*0,08: histórico zero NÃO vira previsão zero
    assert pred[0] == pytest.approx(0.04)
    # Z = 600/800 = 0,75 -> 0,75*0,10 + 0,25*0,02
    assert pred[1] == pytest.approx(0.08)
    assert pred[2] == pytest.approx(0.05)  # sem histórico municipal: mesorregião
    assert pred[3] == pytest.approx(0.3)  # sem nada: média do treino ponderada pela IS


def test_conformal_factor_reaches_target_coverage() -> None:
    rng = np.random.default_rng(1)
    q = np.full(1000, 0.1)
    y = rng.uniform(0, 0.3, 1000)  # o quantil "cru" (0,1) cobre só ~1/3
    w = np.ones(1000)
    c = metrics.fator_conformal(y, q, w, alvo=0.9)
    assert np.mean(y <= c * q) >= 0.9
    assert c == pytest.approx(2.7, abs=0.15)  # 0,9 × 0,3 / 0,1


def test_simulation_replaces_only_the_climate_block() -> None:
    base = pd.DataFrame(
        {
            "cd_municipio_ibge": ["1", "2"],
            "ciclo": ["soja", "soja"],
            "hist_mun_taxa_perda": [0.01, 0.05],  # conhecido no plantio: fica fixo
            "spi3_fim_enchimento": [9.9, 9.9],  # clima da safra de referência: é trocado
            "oni_pre_plantio": [9.9, 9.9],
        }
    )
    clima = pd.DataFrame(
        {
            "cd_municipio_ibge": ["1", "1", "2", "2"],
            "ciclo": ["soja"] * 4,
            "safra_clima": [2011, 2021, 2011, 2021],
            "spi3_fim_enchimento": [-0.5, -2.0, 0.3, -1.8],
            "oni_pre_plantio": [-1.0, -0.9, -1.0, -0.9],
        }
    )
    sim = score.montar_simulacao(base, clima).sort_values(["cd_municipio_ibge", "safra_clima"])
    assert len(sim) == 4  # 2 municípios × 2 anos de clima
    assert sim["hist_mun_taxa_perda"].tolist() == [0.01, 0.01, 0.05, 0.05]
    assert sim["spi3_fim_enchimento"].tolist() == [-0.5, -2.0, 0.3, -1.8]
    assert 9.9 not in sim["oni_pre_plantio"].tolist()  # o ENSO também vem do ano simulado
