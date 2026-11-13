"""Avaliação comparativa: baseline x GLM Tweedie x LightGBM Tweedie x conjunto (média dos
dois), nas duas versões (pré-safra e com clima), com validação temporal e espacial.

    uv run python -m ml.avaliar

Protocolo contra "ajustar ao teste":
- temporal_selecao (safras 2012-2020): onde se compara e escolhe o campeão;
- temporal_teste (safras 2021-2023, inclui a seca de 2021/22): só reportado, nunca usado
  para escolher configuração;
- espacial (5 blocos de mesorregião): generalização para regiões não vistas.

Saídas: runs no MLflow (experimento agrorisk-taxa-perda), docs/ml/comparacao_modelos.md,
docs/ml/*.csv e figuras em docs/ml/.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import mlflow
import numpy as np
import pandas as pd

from ml import data, metrics, models, rastreamento
from ml.validation import dobras_espaciais, dobras_temporais

log = logging.getLogger("ml.avaliar")
SAIDA = data.ROOT / "docs" / "ml"
MODELOS = ("baseline", "glm", "lightgbm", "conjunto")
VERSOES = ("pre_safra", "clima")
ULTIMA_SAFRA_SELECAO = 2020


@dataclass
class Previsoes:
    esquema: str  # temporal | espacial
    versao: str
    modelo: str
    dobra: np.ndarray
    indice: np.ndarray
    mu: np.ndarray


def ajustar_prever(
    modelo: str, versao: str, treino: pd.DataFrame, teste: pd.DataFrame, power: float
) -> np.ndarray:
    y, w = treino[data.ALVO].to_numpy(float), treino[data.PESO].to_numpy(float)
    if modelo == "baseline":
        return models.BaselineHistorico().fit(treino, y, w).predict(teste)
    if modelo == "glm":
        num, cat = data.conjunto(versao)
        m = models.glm_tweedie(num, cat, power)
        m.fit(treino[num + cat], y, glm__sample_weight=w)
        return m.predict(teste[num + cat])
    if modelo == "lightgbm":
        num, cat = data.conjunto_arvores(versao)
        m = models.lightgbm_tweedie(num, cat, power)
        m.fit(treino[num + cat], y, sample_weight=w)
        return m.predict(teste[num + cat])
    raise ValueError(modelo)


def validar(df: pd.DataFrame, esquema: str, versao: str, modelo: str, power: float) -> Previsoes:
    dobras = (
        dobras_temporais(df) if esquema == "temporal" else dobras_espaciais(df, data.GRUPO_ESPACIAL)
    )
    nomes, idx, mus = [], [], []
    for d in dobras:
        mus.append(ajustar_prever(modelo, versao, df.iloc[d.treino], df.iloc[d.teste], power))
        nomes.append(np.full(len(d.teste), d.nome))
        idx.append(d.teste)
    return Previsoes(
        esquema, versao, modelo, np.concatenate(nomes), np.concatenate(idx), np.concatenate(mus)
    )


def conjunto(glm: Previsoes, lgbm: Previsoes) -> Previsoes:
    """Média simples das taxas previstas. O GLM extrapola (link log), a árvore não; a média
    combina o ranqueamento da árvore com a capacidade do GLM de prever níveis fora do treino."""
    assert np.array_equal(glm.indice, lgbm.indice)
    mu = (glm.mu + lgbm.mu) / 2
    return Previsoes(glm.esquema, glm.versao, "conjunto", glm.dobra, glm.indice, mu)


def periodos(df: pd.DataFrame, p: Previsoes) -> dict[str, np.ndarray]:
    """Máscaras de avaliação: temporal se divide em seleção e teste final."""
    if p.esquema == "espacial":
        return {"espacial": np.ones(len(p.indice), bool)}
    safra = df["safra_inicio"].to_numpy()[p.indice]
    return {
        "temporal_selecao": safra <= ULTIMA_SAFRA_SELECAO,
        "temporal_teste": safra > ULTIMA_SAFRA_SELECAO,
    }


def avaliar(df: pd.DataFrame, p: Previsoes, mascara: np.ndarray) -> dict[str, float]:
    t = df.iloc[p.indice[mascara]]
    y, w, mu = t[data.ALVO].to_numpy(float), t[data.PESO].to_numpy(float), p.mu[mascara]
    res = metrics.resumo(y, mu, w)
    g = pd.DataFrame({"d": p.dobra[mascara], "y": y, "mu": mu, "w": w}).groupby("d")
    dev = g.apply(lambda x: metrics.deviance_tweedie(x["y"], x["mu"], x["w"]), include_groups=False)
    res["deviance_dobra_desvio"] = float(dev.std()) if len(dev) > 1 else float("nan")
    return res


def tabela_safras_extremas(df: pd.DataFrame, prevs: list[Previsoes], n: int = 6) -> pd.DataFrame:
    """As n combinações safra × ciclo de maior perda observada no período temporal (2012-2023),
    escolhidas pelos dados, e a razão prevista/observada de cada modelo."""
    temporais = [p for p in prevs if p.esquema == "temporal"]
    t0 = df.iloc[temporais[0].indice]
    base = t0[["safra_inicio", "ciclo", data.ALVO, data.PESO]].copy()
    base["perda"] = base[data.ALVO] * base[data.PESO]
    agg = base.groupby(["safra_inicio", "ciclo"], observed=True)[["perda", data.PESO]].sum()
    agg["taxa_observada"] = agg["perda"] / agg[data.PESO]
    linhas = []
    for (safra, ciclo), row in agg.nlargest(n, "taxa_observada").iterrows():
        linha = {
            "safra": f"{safra}/{str(safra + 1)[-2:]}",
            "ciclo": ciclo,
            "periodo": "teste" if safra > ULTIMA_SAFRA_SELECAO else "seleção",
            "taxa_observada": row["taxa_observada"],
        }
        for p in temporais:
            t = df.iloc[p.indice]
            m = (t["safra_inicio"].to_numpy() == safra) & (
                t["ciclo"].astype(str) == ciclo
            ).to_numpy()
            w = t[data.PESO].to_numpy()[m]
            linha[f"{p.modelo}_{p.versao}"] = np.sum(p.mu[m] * w) / w.sum() / row["taxa_observada"]
        linhas.append(linha)
    return pd.DataFrame(linhas)


def _estilo(ax: plt.Axes) -> None:
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="y", color="#e1e0d9", linewidth=0.6)


def figura_calibracao(df: pd.DataFrame, prevs: list[Previsoes], caminho: Path) -> None:
    sel = {p.versao: p for p in prevs if p.esquema == "temporal" and p.modelo == "conjunto"}
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.8), sharey=True)
    for ax, versao in zip(axes, VERSOES, strict=True):
        p = sel[versao]
        t = df.iloc[p.indice]
        tab = metrics.tabela_decis(t[data.ALVO], p.mu, t[data.PESO])
        x = np.arange(1, len(tab) + 1)
        ax.bar(x - 0.2, 100 * tab["taxa_prevista"], width=0.38, color="#86b6ef", label="prevista")
        ax.bar(x + 0.2, 100 * tab["taxa_observada"], width=0.38, color="#2a78d6", label="observada")
        ax.set_xticks(x)
        ax.set_xlabel("decil de risco previsto (exposição)")
        ax.set_title(f"Conjunto GLM+LightGBM — {versao.replace('_', '-')}", loc="left", fontsize=10)
        _estilo(ax)
    axes[0].set_ylabel("taxa de perda (%)")
    axes[0].legend(frameon=False)
    titulo = "Calibração por decil na validação temporal (safras 2012–2023)"
    fig.suptitle(titulo, x=0.01, ha="left", fontsize=11)
    fig.tight_layout()
    fig.savefig(caminho, dpi=130)
    plt.close(fig)


def figura_por_safra(df: pd.DataFrame, prevs: list[Previsoes], caminho: Path) -> None:
    """Perda agregada da soja por safra: observada x prevista pelas duas versões (conjunto)."""
    sel = {p.versao: p for p in prevs if p.esquema == "temporal" and p.modelo == "conjunto"}
    t = df.iloc[sel["clima"].indice].copy()
    t["mu_clima"] = sel["clima"].mu
    t["mu_pre"] = sel["pre_safra"].mu
    t = t[t["ciclo"].astype(str) == "soja"]
    w = t[data.PESO]
    por_safra = t["safra_inicio"]
    g = pd.DataFrame(
        {
            "observada": (t[data.ALVO] * w).groupby(por_safra).sum(),
            "pre_safra": (t["mu_pre"] * w).groupby(por_safra).sum(),
            "clima": (t["mu_clima"] * w).groupby(por_safra).sum(),
        }
    ).div(w.groupby(por_safra).sum(), axis=0)
    fig, ax = plt.subplots(figsize=(9, 3.6))
    estilo = {
        "observada": ("#0b0b0b", "observada"),
        "pre_safra": ("#eb6834", "prevista pré-safra"),
        "clima": ("#2a78d6", "prevista com clima"),
    }
    for col, (cor, rotulo) in estilo.items():
        ax.plot(g.index, 100 * g[col], color=cor, lw=2, marker="o", ms=4, label=rotulo)
    ax.axvspan(ULTIMA_SAFRA_SELECAO + 0.5, g.index.max() + 0.5, color="#f0efec", zorder=0)
    ax.text(g.index.max() + 0.4, 100 * g.to_numpy().max(), "teste final", ha="right",
            va="top", color="#52514e", fontsize=8)  # fmt: skip
    ax.set_ylabel("taxa de perda (%)")
    ax.set_xlabel("safra (ano de início); cada uma prevista só com as safras anteriores")
    ax.set_title("Soja: perda agregada por safra na validação temporal", loc="left", fontsize=11)
    ax.legend(frameon=False, loc="upper left")
    _estilo(ax)
    fig.tight_layout()
    fig.savefig(caminho, dpi=130)
    plt.close(fig)


def cobertura_quantil(df: pd.DataFrame, alpha: float = 0.9) -> dict[str, float]:
    """Cobertura do limite superior P90 (versão clima) na validação temporal, crua e com o fator
    conformal calibrado só no período de seleção."""
    num, cat = data.conjunto_arvores("clima")
    ys, qs, ws, sel = [], [], [], []
    for d in dobras_temporais(df):
        tr, te = df.iloc[d.treino], df.iloc[d.teste]
        m = models.lightgbm_quantil(num, cat, alpha)
        m.fit(tr[num + cat], tr[data.ALVO], sample_weight=tr[data.PESO])
        ys.append(te[data.ALVO].to_numpy(float))
        qs.append(m.predict(te[num + cat]))
        ws.append(te[data.PESO].to_numpy(float))
        sel.append(np.full(len(te), int(d.nome[-4:]) <= ULTIMA_SAFRA_SELECAO))
    y, q, w, sel = map(np.concatenate, (ys, qs, ws, sel))
    fator = metrics.fator_conformal(y[sel], q[sel], w[sel], alvo=alpha)

    def cob(mascara: np.ndarray, c: float) -> float:
        return float(np.sum(w[mascara] * (y[mascara] <= c * q[mascara])) / w[mascara].sum())

    return {
        "temporal_selecao": cob(sel, 1.0),
        "temporal_teste": cob(~sel, 1.0),
        "fator_conformal": fator,
        "temporal_teste_conformal": cob(~sel, fator),
    }


def metricas_por_ciclo(df: pd.DataFrame, prevs: list[Previsoes]) -> pd.DataFrame:
    linhas = []
    for p in prevs:
        if p.esquema != "temporal":
            continue
        t = df.iloc[p.indice]
        ciclos = t["ciclo"].astype(str).to_numpy()
        for ciclo in sorted(set(ciclos)):
            m = ciclos == ciclo
            r = metrics.resumo(t[data.ALVO].to_numpy()[m], p.mu[m], t[data.PESO].to_numpy()[m])
            linhas.append({"ciclo": ciclo, "versao": p.versao, "modelo": p.modelo, **r})
    return pd.DataFrame(linhas)


def sensibilidade_tweedie(df: pd.DataFrame) -> pd.DataFrame:
    """Potência Tweedie no LightGBM com clima, só no período de seleção."""
    df_sel = df[df["safra_inicio"] <= ULTIMA_SAFRA_SELECAO].reset_index(drop=True)
    linhas = []
    for power in (1.3, 1.5, 1.7):
        p = validar(df_sel, "temporal", "clima", "lightgbm", power)
        t = df_sel.iloc[p.indice]
        y, w = t[data.ALVO], t[data.PESO]
        linhas.append(
            {
                "tweedie_power": power,
                "gini": metrics.gini_normalizado(y, p.mu, w),
                "mae_ponderado": metrics.mae_ponderado(y, p.mu, w),
                "deviance_p1.5": metrics.deviance_tweedie(y, p.mu, w),
            }
        )
    return pd.DataFrame(linhas)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    SAIDA.mkdir(parents=True, exist_ok=True)
    df = data.carregar(somente_treino=True).reset_index(drop=True)
    log.info("Treino/validação: %d células maduras, safras %d-%d", len(df),
             df["safra_inicio"].min(), df["safra_inicio"].max())  # fmt: skip
    rastreamento.configurar()

    prevs: list[Previsoes] = []
    linhas = []
    with mlflow.start_run(run_name=f"avaliacao-{datetime.now(UTC):%Y%m%d-%H%M}") as pai:
        mlflow.log_params(
            {
                "celulas": len(df),
                "tweedie_power": models.TWEEDIE_POWER,
                "ultima_safra_selecao": ULTIMA_SAFRA_SELECAO,
                "dobras_espaciais": 5,
            }
        )
        for esquema in ("temporal", "espacial"):
            for versao in VERSOES:
                atuais = {}
                for modelo in ("baseline", "glm", "lightgbm"):
                    if modelo == "baseline" and versao == "clima":
                        continue  # o baseline é o mesmo nas duas versões
                    log.info("validando %s / %s / %s", esquema, versao, modelo)
                    atuais[modelo] = validar(df, esquema, versao, modelo, models.TWEEDIE_POWER)
                atuais["conjunto"] = conjunto(atuais["glm"], atuais["lightgbm"])
                for modelo, p in atuais.items():
                    prevs.append(p)
                    for periodo, mascara in periodos(df, p).items():
                        res = avaliar(df, p, mascara)
                        with mlflow.start_run(run_name=f"{periodo}-{versao}-{modelo}", nested=True):
                            mlflow.log_params(
                                {"esquema": periodo, "versao": versao, "modelo": modelo}
                            )
                            mlflow.log_metrics(res)
                        linhas.append(
                            {"esquema": periodo, "versao": versao, "modelo": modelo, **res}
                        )

        comp = pd.DataFrame(linhas)
        base = comp[comp.modelo == "baseline"].set_index("esquema")["deviance"]
        comp["skill_deviance_vs_baseline"] = 1 - comp["deviance"] / comp["esquema"].map(base)
        por_ciclo = metricas_por_ciclo(df, prevs)
        sens = sensibilidade_tweedie(df)
        extremas = tabela_safras_extremas(df, prevs)
        cobertura = cobertura_quantil(df)
        mlflow.log_metrics({f"cobertura_p90_{k}": v for k, v in cobertura.items()})

        comp.to_csv(SAIDA / "comparacao_modelos.csv", index=False)
        por_ciclo.to_csv(SAIDA / "comparacao_por_ciclo.csv", index=False)
        extremas.to_csv(SAIDA / "safras_extremas.csv", index=False)
        sens.to_csv(SAIDA / "sensibilidade_tweedie.csv", index=False)
        pd.DataFrame([cobertura]).to_csv(SAIDA / "cobertura_p90.csv", index=False)
        figura_calibracao(df, prevs, SAIDA / "calibracao_decis.png")
        figura_por_safra(df, prevs, SAIDA / "soja_por_safra.png")
        escrever_relatorio(
            comp=comp, por_ciclo=por_ciclo, extremas=extremas, sens=sens,
            cobertura=cobertura, n=len(df), run_id=pai.info.run_id,
        )  # fmt: skip
        mlflow.log_artifacts(str(SAIDA), artifact_path="relatorio")
    log.info("Relatório: %s", SAIDA / "comparacao_modelos.md")


def _md(df: pd.DataFrame, decimais: int = 4) -> str:
    return df.to_markdown(index=False, floatfmt=f".{decimais}f")


def escrever_relatorio(
    *,
    comp: pd.DataFrame,
    por_ciclo: pd.DataFrame,
    extremas: pd.DataFrame,
    sens: pd.DataFrame,
    cobertura: dict[str, float],
    n: int,
    run_id: str,
) -> None:
    ordem_esq = {"temporal_selecao": 0, "temporal_teste": 1, "espacial": 2}
    ordem_mod = {m: i for i, m in enumerate(MODELOS)}
    comp = comp.assign(_e=comp.esquema.map(ordem_esq), _m=comp.modelo.map(ordem_mod))
    comp = comp.sort_values(["_e", "versao", "_m"], ascending=[True, False, True])
    colunas = [
        "esquema", "versao", "modelo", "deviance", "skill_deviance_vs_baseline", "gini",
        "lift_decil_10", "mae_ponderado", "razao_prev_obs", "deviance_dobra_desvio",
    ]  # fmt: skip
    cols_ciclo = [
        "ciclo",
        "versao",
        "modelo",
        "deviance",
        "gini",
        "lift_decil_10",
        "razao_prev_obs",
    ]
    tab_ciclo = por_ciclo[cols_ciclo].sort_values(["ciclo", "versao", "modelo"])
    sel, tst = cobertura["temporal_selecao"], cobertura["temporal_teste"]
    fator, tst_c = cobertura["fator_conformal"], cobertura["temporal_teste_conformal"]
    texto = f"""# Comparação de modelos — taxa de perda

> Gerado por `ml/avaliar.py` (run MLflow `{run_id}`). Não edite à mão.

- **Dados:** {n:,} células município × ciclo × safra com alvo maduro (safras 2006/07 a 2023/24).
- **Alvo:** taxa de perda = Σ indenização / Σ IS, peso = IS, Tweedie p = {models.TWEEDIE_POWER}.
- **temporal_selecao:** janela expansível, safras 2012–{ULTIMA_SAFRA_SELECAO}, cada uma prevista
  só com as anteriores. **É aqui que o campeão é escolhido.**
- **temporal_teste:** safras {ULTIMA_SAFRA_SELECAO + 1}–2023 (inclui a seca de 2021/22), mesmo
  protocolo. Só reportado: nenhuma escolha olhou estes números.
- **espacial:** 5 blocos de mesorregiões fora do treino.
- **Métricas ponderadas pela IS.** Deviance: menor é melhor. Skill = 1 − deviance/deviance do
  baseline. Gini: capacidade de ranquear (0 = aleatório). Lift: taxa no decil de maior risco
  previsto ÷ taxa geral. Razão prev/obs: calibração em nível (1 = perfeito).

## Tabela comparativa

{_md(comp[colunas])}

## Por ciclo (validação temporal, 2012–2023)

{_md(tab_ciclo)}

## Safras extremas (validação temporal)

As 6 combinações safra × ciclo de maior perda observada em 2012–2023, escolhidas pelos dados.
Valores = perda prevista ÷ observada (1 = acertou o nível; 0,2 = previu só 20% da perda).

{_md(extremas, 3)}

## Sensibilidade da potência Tweedie (LightGBM com clima, período de seleção)

{_md(sens)}

## Incerteza

Cobertura do limite superior P90 (LightGBM quantílico, versão clima): fração da exposição cuja
taxa observada ficou abaixo do previsto (alvo: 90%).

- Quantílico cru: seleção **{sel:.1%}** · teste **{tst:.1%}**. Subcobre porque os anos de
  teste trazem choques maiores que os do treino.
- Com calibração conformal: fator **×{fator:.2f}** calibrado só na seleção e aplicado sem
  ajuste no teste: cobertura no teste **{tst_c:.1%}**. É este P90 calibrado que a Fase 5 usa.

![Calibração](calibracao_decis.png)

![Soja por safra](soja_por_safra.png)
"""
    (SAIDA / "comparacao_modelos.md").write_text(texto, encoding="utf-8")


if __name__ == "__main__":
    main()
