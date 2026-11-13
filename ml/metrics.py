"""Métricas ponderadas pela exposição (IS). Todas recebem a taxa observada y, a taxa prevista mu
e o peso w (IS da célula), porque o que importa para a carteira é a perda em R$, não a média
das taxas de células pequenas.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.metrics import mean_tweedie_deviance


def deviance_tweedie(y, mu, w, power: float = 1.5) -> float:
    """Deviance Tweedie média ponderada: a métrica coerente com a função de perda dos modelos."""
    mu = np.clip(np.asarray(mu, float), 1e-9, None)
    return float(mean_tweedie_deviance(y, mu, sample_weight=w, power=power))


def mae_ponderado(y, mu, w) -> float:
    y, mu, w = (np.asarray(a, float) for a in (y, mu, w))
    return float(np.sum(w * np.abs(y - mu)) / np.sum(w))


def _area_lorenz(y, w, ordem) -> float:
    """Área sob a curva de Lorenz (perda acumulada x exposição acumulada), ordenando do maior
    risco previsto para o menor."""
    y, w = np.asarray(y, float)[ordem], np.asarray(w, float)[ordem]
    perda = y * w
    x = np.concatenate([[0], np.cumsum(w) / w.sum()])
    lz = np.concatenate([[0], np.cumsum(perda) / perda.sum()])
    return float(np.trapezoid(lz, x))


def gini_normalizado(y, mu, w) -> float:
    """Capacidade de ranquear (0 = aleatório, 1 = ordem perfeita). Gini do modelo / Gini ideal."""
    y, mu, w = (np.asarray(a, float) for a in (y, mu, w))
    if np.sum(y * w) == 0:
        return float("nan")
    gini = 2 * _area_lorenz(y, w, np.argsort(-mu, kind="stable")) - 1
    ideal = 2 * _area_lorenz(y, w, np.argsort(-y, kind="stable")) - 1
    return float(gini / ideal) if ideal > 0 else float("nan")


def tabela_decis(y, mu, w, n: int = 10) -> pd.DataFrame:
    """Decis de exposição pelo risco previsto: taxa prevista x observada em cada decil."""
    d = pd.DataFrame({"y": y, "mu": mu, "w": w}).sort_values("mu", kind="stable")
    # ponto médio da exposição acumulada de cada célula: evita que a última célula de um
    # decil "escorregue" para o seguinte
    meio = (d["w"].cumsum() - d["w"] / 2) / d["w"].sum()
    d["decil"] = np.minimum((meio * n).astype(int), n - 1) + 1
    g = d.groupby("decil").apply(
        lambda x: pd.Series(
            {
                "exposicao": x["w"].sum(),
                "taxa_prevista": np.sum(x["mu"] * x["w"]) / x["w"].sum(),
                "taxa_observada": np.sum(x["y"] * x["w"]) / x["w"].sum(),
            }
        ),
        include_groups=False,
    )
    return g


def lift_decil_superior(y, mu, w) -> float:
    """Taxa observada no decil de maior risco previsto / taxa observada geral."""
    t = tabela_decis(y, mu, w)
    geral = np.sum(np.asarray(y) * np.asarray(w)) / np.sum(w)
    return float(t["taxa_observada"].iloc[-1] / geral) if geral > 0 else float("nan")


def razao_prevista_observada(y, mu, w) -> float:
    """Perda prevista / perda observada no agregado (1 = calibrado em nível)."""
    y, mu, w = (np.asarray(a, float) for a in (y, mu, w))
    obs = np.sum(y * w)
    return float(np.sum(mu * w) / obs) if obs > 0 else float("nan")


def resumo(y, mu, w, power: float = 1.5) -> dict[str, float]:
    return {
        "deviance": deviance_tweedie(y, mu, w, power),
        "mae_ponderado": mae_ponderado(y, mu, w),
        "gini": gini_normalizado(y, mu, w),
        "lift_decil_10": lift_decil_superior(y, mu, w),
        "razao_prev_obs": razao_prevista_observada(y, mu, w),
    }


def fator_conformal(y, q, w, alvo: float = 0.9) -> float:
    """Menor fator c tal que a fração da exposição com y <= c × q atinja o alvo (conformal
    split com escore multiplicativo y/q). Calibrado num período, aplicado sem ajuste em outro."""
    y, q, w = (np.asarray(a, float) for a in (y, q, w))
    escore = np.where(q > 0, y / np.maximum(q, 1e-9), np.where(y > 0, np.inf, 0.0))
    ordem = np.argsort(escore)
    acum = np.cumsum(w[ordem]) / w.sum()
    return float(escore[ordem][np.searchsorted(acum, alvo)])
