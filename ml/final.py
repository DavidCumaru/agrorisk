"""Treino final, registro no MLflow e explicabilidade (SHAP).

    uv run python -m ml.final                      # depois de `python -m ml.avaliar`
    uv run python -m ml.final --somente-exportar   # só refaz os bundles do champion

- Campeão de cada versão (pré-safra e clima) = menor deviance no período de SELEÇÃO da
  validação temporal (docs/ml/comparacao_modelos.csv). O teste final não entra na escolha.
- Treina com todas as células maduras e registra no Model Registry com alias "champion":
  agrorisk_taxa_perda_pre_safra, agrorisk_taxa_perda_clima e agrorisk_taxa_perda_clima_p90
  (limite superior P90 já multiplicado pelo fator conformal).
- Todos como pyfunc (ModeloAgroRisk): recebem categóricas como texto (o que uma API envia)
  e as convertem para as categorias do treino antes de prever.
- SHAP do componente LightGBM com clima: importância global, dependência das variáveis
  climáticas e explicação local de um município × safra.
"""

from __future__ import annotations

import argparse
import json
import logging
import shutil

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import mlflow
import numpy as np
import pandas as pd
import shap
from mlflow.models import infer_signature
from mlflow.tracking import MlflowClient

from ml import data, models, rastreamento

log = logging.getLogger("ml.final")
SAIDA = data.ROOT / "docs" / "ml"
NOME_REGISTRO = "agrorisk_taxa_perda_{versao}"


class ModeloAgroRisk(mlflow.pyfunc.PythonModel):
    """Média das previsões dos componentes (1 = modelo único; 2 = conjunto GLM + LightGBM),
    vezes um fator (1 para a taxa esperada; fator conformal para o P90)."""

    def __init__(
        self,
        componentes: list[tuple[object, list[str]]],
        categorias: dict[str, list[str]],
        fator: float = 1.0,
    ) -> None:
        self.componentes = componentes
        self.categorias = categorias
        self.fator = fator

    def _preparar(self, x: pd.DataFrame) -> pd.DataFrame:
        x = x.copy()
        for col, cats in self.categorias.items():
            if col in x:
                x[col] = pd.Categorical(x[col].astype(str), categories=cats)
        return x

    def prever(self, x: pd.DataFrame) -> np.ndarray:
        """Taxa de perda limitada a [0, 1]: fisicamente, a indenização vai de zero à IS.
        Sem o limite, o GLM (link log) extrapola fora da distribuição (ex.: milho 2ª no RS,
        quase sem safrinha, com o clima de 2020/21 dava 163%) e o quantílico do LightGBM
        pode sair negativo."""
        x = self._preparar(x)
        previsoes = [m.predict(x[cols]) for m, cols in self.componentes]
        return np.clip(self.fator * np.mean(previsoes, axis=0), 0.0, 1.0)

    def predict(self, context, model_input: pd.DataFrame, params=None) -> np.ndarray:
        return self.prever(model_input)


def escolher_campeao(versao: str) -> str:
    comp = pd.read_csv(SAIDA / "comparacao_modelos.csv")
    sel = comp[
        (comp.esquema == "temporal_selecao") & (comp.versao == versao) & (comp.modelo != "baseline")
    ]
    return str(sel.sort_values("deviance").iloc[0]["modelo"])


def ajustar(tipo: str, versao: str, df: pd.DataFrame) -> tuple[object, list[str]]:
    """Ajusta um componente e devolve (modelo, colunas que ele usa)."""
    y, w = df[data.ALVO], df[data.PESO]
    if tipo == "glm":
        num, cat = data.conjunto(versao)
        m = models.glm_tweedie(num, cat)
        m.fit(df[num + cat], y, glm__sample_weight=w)
    elif tipo == "lightgbm":
        num, cat = data.conjunto_arvores(versao)
        m = models.lightgbm_tweedie(num, cat)
        m.fit(df[num + cat], y, sample_weight=w)
    elif tipo == "quantil_p90":
        num, cat = data.conjunto_arvores(versao)
        m = models.lightgbm_quantil(num, cat, alpha=0.9)
        m.fit(df[num + cat], y, sample_weight=w)
    else:
        raise ValueError(tipo)
    return m, num + cat


def categorias_treino(df: pd.DataFrame) -> dict[str, list[str]]:
    cols = data.CATEGORICAS_PRE + data.CATEGORICAS_REAL
    return {c: [str(v) for v in df[c].cat.categories] for c in cols}


def exemplo_entrada(df: pd.DataFrame, colunas: list[str]) -> pd.DataFrame:
    x = df[colunas].head(5).copy()
    for c in x.columns:
        if isinstance(x[c].dtype, pd.CategoricalDtype):
            x[c] = x[c].astype(str)
    return x


def registrar(modelo: ModeloAgroRisk, exemplo: pd.DataFrame, nome: str, tags: dict) -> None:
    assinatura = infer_signature(exemplo, modelo.prever(exemplo))
    info = mlflow.pyfunc.log_model(
        name="modelo", python_model=modelo, signature=assinatura, input_example=exemplo,
        registered_model_name=nome, code_paths=[str(data.ROOT / "ml")],
    )  # fmt: skip
    cliente = MlflowClient()
    versao_reg = info.registered_model_version
    cliente.set_registered_model_alias(nome, "champion", versao_reg)
    for k, v in tags.items():
        cliente.set_model_version_tag(nome, versao_reg, k, str(v))
    log.info("registrado %s v%s (alias champion)", nome, versao_reg)
    exportar_bundle(nome, versao_reg)


def exportar_bundle(nome: str, versao_reg: str) -> None:
    """Copia o artefato da versão champion para data/ml/modelos/<nome>/ (bundle portátil).

    O registro guarda caminhos absolutos do host (no Windows, C:/...), que o container Linux
    do Airflow não resolve. O bundle é uma cópia exata do artefato registrado, com um
    registro.json que aponta a versão de origem: o scoring e a API carregam daqui."""
    destino = data.DATA_DIR / "ml" / "modelos" / nome
    if destino.exists():
        shutil.rmtree(destino)
    destino.parent.mkdir(parents=True, exist_ok=True)
    mlflow.artifacts.download_artifacts(f"models:/{nome}/{versao_reg}", dst_path=str(destino))
    # Proveniência junto do bundle (o container não lê o registro): tags da versão e
    # parâmetros do run de treino, como o intervalo de safras usado (o monitoramento usa).
    cliente = MlflowClient()
    mv = cliente.get_model_version(nome, str(versao_reg))
    registro = {
        "nome": nome,
        "versao": str(versao_reg),
        "alias": "champion",
        "run_id": mv.run_id,
        "tags": dict(mv.tags),
        "parametros_treino": dict(cliente.get_run(mv.run_id).data.params),
    }
    (destino / "registro.json").write_text(
        json.dumps(registro, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    log.info("bundle exportado: %s", destino)


def reexportar_champions() -> None:
    """Reexporta os bundles das versões champion atuais, sem retreinar."""
    rastreamento.configurar()
    cliente = MlflowClient()
    for nome in [NOME_REGISTRO.format(versao=v) for v in ("pre_safra", "clima")] + [
        "agrorisk_taxa_perda_clima_p90"
    ]:
        exportar_bundle(nome, cliente.get_model_version_by_alias(nome, "champion").version)


def explicar(m, x: pd.DataFrame, df: pd.DataFrame) -> pd.DataFrame:
    """SHAP no espaço do link (log): contribuições aditivas no log = efeitos multiplicativos
    na taxa prevista. Amostra de 6.000 células para a importância global."""
    amostra = x.sample(min(6000, len(x)), random_state=42)
    explainer = shap.TreeExplainer(m)
    valores = explainer(amostra)

    imp = (
        pd.DataFrame({"feature": amostra.columns, "shap_medio_abs": np.abs(valores.values).mean(0)})
        .sort_values("shap_medio_abs", ascending=False)
        .reset_index(drop=True)
    )
    top = imp.head(18).iloc[::-1]
    clima = set(data.NUMERICAS_REAL + data.CATEGORICAS_REAL)
    cores = ["#2a78d6" if f in clima else "#898781" for f in top["feature"]]
    fig, ax = plt.subplots(figsize=(8, 6))
    ax.barh(top["feature"], top["shap_medio_abs"], color=cores)
    ax.set_xlabel("|SHAP| médio (escala log da taxa)")
    titulo = (
        "Importância global: LightGBM com clima\n"
        "azul = clima da safra; cinza = conhecido no plantio"
    )
    ax.set_title(titulo, loc="left", fontsize=10)
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(SAIDA / "shap_importancia.png", dpi=130)
    plt.close(fig)

    principais = [
        ("spi3_fim_enchimento", "SPI-3 no fim do enchimento"),
        ("dias_tmax32_florescimento", "dias com Tmax > 32 °C no florescimento"),
        ("max_dias_secos_reprodutivo", "maior sequência seca no período reprodutivo"),
        ("prec_colheita_anomalia_pct", "anomalia de chuva na colheita (%)"),
    ]
    ciclo = amostra["ciclo"].astype(str).to_numpy()
    cores_ciclo = {
        "soja": "#2a78d6",
        "milho_1a_safra": "#eb6834",
        "milho_2a_safra": "#1baf7a",
        "trigo": "#eda100",
    }
    fig, axes = plt.subplots(2, 2, figsize=(10, 7))
    for ax, (feat, rotulo) in zip(axes.flat, principais, strict=True):
        j = list(amostra.columns).index(feat)
        for c, cor in cores_ciclo.items():
            msk = ciclo == c
            ax.scatter(amostra[feat].to_numpy()[msk], valores.values[msk, j], s=4, alpha=0.35,
                       color=cor, label=c.replace("_", " "))  # fmt: skip
        ax.axhline(0, color="#c3c2b7", lw=0.8)
        ax.set_xlabel(rotulo)
        ax.set_ylabel("SHAP (log da taxa)")
        ax.spines[["top", "right"]].set_visible(False)
    axes[0, 0].legend(frameon=False, markerscale=3, fontsize=8)
    fig.suptitle("Dependência SHAP das variáveis climáticas, por ciclo", x=0.01, ha="left")
    fig.tight_layout()
    fig.savefig(SAIDA / "shap_dependencia.png", dpi=130)
    plt.close(fig)

    # explicação local: Cascavel (PR), soja 2021/22 (seca de La Niña)
    alvo = df[
        (df["cd_municipio_ibge"] == "4104808")
        & (df["ciclo"].astype(str) == "soja")
        & (df["safra_inicio"] == 2021)
    ]
    if not alvo.empty:
        linha = x.loc[alvo.index]
        v = explainer(linha)
        local = (
            pd.DataFrame(
                {
                    "feature": linha.columns,
                    "valor": linha.iloc[0].astype(str).values,
                    "shap": v.values[0],
                }
            )
            .assign(efeito_multiplicativo=lambda d: np.exp(d["shap"]))
            .sort_values("shap", key=np.abs, ascending=False)
            .head(10)
        )
        base = float(np.exp(v.base_values[0]))
        prevista = float(m.predict(linha)[0])
        observada = float(alvo[data.ALVO].iloc[0])
        texto = (
            "# Explicação local — Cascavel (PR), soja 2021/22\n\n"
            "Componente LightGBM do modelo com clima, treinado com todas as safras maduras.\n\n"
            f"- Taxa base do modelo (média em log): {base:.2%}\n"
            f"- Taxa prevista com o clima da safra: **{prevista:.2%}**\n"
            f"- Taxa observada no PSR: **{observada:.2%}**\n\n"
            "Top 10 contribuições (SHAP na escala log; efeito multiplicativo = exp(SHAP)):\n\n"
            f"{local.to_markdown(index=False, floatfmt='.3f')}\n"
        )
        (SAIDA / "shap_local_cascavel_soja_2021.md").write_text(texto, encoding="utf-8")
    imp.to_csv(SAIDA / "shap_importancia.csv", index=False)
    return imp


def main(argv: list[str] | None = None) -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--somente-exportar",
        action="store_true",
        help="só reexporta os bundles das versões champion (sem retreinar)",
    )
    if parser.parse_args(argv).somente_exportar:
        reexportar_champions()
        return
    df = data.carregar(somente_treino=True).reset_index(drop=True)
    categorias = categorias_treino(df)
    rastreamento.configurar()
    safras = f"{df.safra_inicio.min()}-{df.safra_inicio.max()}"

    for versao in ("pre_safra", "clima"):
        campeao = escolher_campeao(versao)
        tipos = ["glm", "lightgbm"] if campeao == "conjunto" else [campeao]
        with mlflow.start_run(run_name=f"final-{versao}-{campeao}"):
            mlflow.log_params(
                {"versao": versao, "modelo": campeao, "celulas": len(df),
                 "tweedie_power": models.TWEEDIE_POWER, "safras": safras}
            )  # fmt: skip
            componentes = [ajustar(t, versao, df) for t in tipos]
            modelo = ModeloAgroRisk(componentes, categorias)
            colunas = sorted(
                {c for _, cols in componentes for c in cols}, key=list(df.columns).index
            )
            uso = "decisao de credito" if versao == "pre_safra" else "mecanismos e cenarios"
            registrar(modelo, exemplo_entrada(df, colunas), NOME_REGISTRO.format(versao=versao),
                      {"versao": versao, "modelo": campeao, "uso": uso})  # fmt: skip
            if versao == "clima":
                lgbm, cols = (
                    ajustar("lightgbm", versao, df)
                    if "lightgbm" not in tipos
                    else (componentes[tipos.index("lightgbm")])
                )
                imp = explicar(lgbm, df[cols], df)
                mlflow.log_artifacts(str(SAIDA), artifact_path="explicabilidade")
                mlflow.log_dict(imp.head(20).to_dict("records"), "shap_top20.json")

    fator = float(pd.read_csv(SAIDA / "cobertura_p90.csv")["fator_conformal"].iloc[0])
    with mlflow.start_run(run_name="final-clima-quantil-p90"):
        mlflow.log_params({"fator_conformal": fator, "safras": safras})
        q, cols = ajustar("quantil_p90", "clima", df)
        modelo = ModeloAgroRisk([(q, cols)], categorias, fator=fator)
        registrar(modelo, exemplo_entrada(df, cols), "agrorisk_taxa_perda_clima_p90",
                  {"versao": "clima", "uso": "limite superior P90 calibrado (conformal)",
                   "fator_conformal": f"{fator:.4f}"})  # fmt: skip


if __name__ == "__main__":
    main()
