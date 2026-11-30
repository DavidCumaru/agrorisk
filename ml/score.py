"""Scoring por cenários: simulação da taxa de perda com o clima reamostrado da história.

    uv run python -m ml.score [--safra-referencia 2025]

Para cada município × ciclo, mantém as features conhecidas no plantio da safra de
referência (histórico, PAM, ZARC, atributos) e substitui o bloco climático (clima da safra +
estado do ENSO) pelo clima REALIZADO de cada safra histórica do mesmo município × ciclo
(1991 até a última safra completa). Cada substituição é um "ano simulado": a pergunta é
"se o clima de 2021/22 se repetisse na carteira de hoje, qual seria a taxa de perda?".

O modelo é o campeão com clima (bundle exportado por ml.final) e o P90 calibrado.
Saída: data/ml/score_simulacao/safra_ref=AAAA/part.parquet (município × ciclo × ano de
clima), lida pelo dbt. A exposição, a fração mitigada por seguro e a agregação por cenário
ficam no dbt, onde são testáveis e documentadas.
"""

from __future__ import annotations

import argparse
import json
import logging
from datetime import UTC, datetime
from pathlib import Path

import duckdb
import mlflow
import numpy as np
import pandas as pd

from ml import data, rastreamento

log = logging.getLogger("ml.score")
BUNDLES = data.DATA_DIR / "ml" / "modelos"
SAIDA = data.DATA_DIR / "ml" / "score_simulacao"
MODELO_TAXA = "agrorisk_taxa_perda_clima"
MODELO_P90 = "agrorisk_taxa_perda_clima_p90"
PRIMEIRA_SAFRA_CLIMA = 1991

# Bloco substituído pelo clima do ano simulado: o clima da safra e o estado do ENSO (o
# cenário La Niña inclui o ENSO pré-plantio de La Niña, não só a chuva).
BLOCO_CLIMA = [
    *data.NUMERICAS_REAL,
    *data.CATEGORICAS_REAL,
    "oni_pre_plantio",
    "fase_enso_pre_plantio",
]


def carregar_bundle(nome: str) -> tuple[mlflow.pyfunc.PyFuncModel, dict]:
    caminho = BUNDLES / nome
    registro = json.loads((caminho / "registro.json").read_text(encoding="utf-8"))
    return mlflow.pyfunc.load_model(str(caminho)), registro


def ler(consulta: str) -> pd.DataFrame:
    con = duckdb.connect(str(data.DB_PATH), read_only=True)
    try:
        return con.sql(consulta).df()
    finally:
        con.close()


def prever(modelo: mlflow.pyfunc.PyFuncModel, df: pd.DataFrame) -> np.ndarray:
    """Previsão de um bundle: seleciona as colunas da assinatura e passa as categóricas como
    texto (o contrato dos modelos registrados)."""
    cols = [i.name for i in modelo.metadata.get_input_schema().inputs]
    entrada = df[cols].copy()
    for c in entrada.columns:
        if isinstance(entrada[c].dtype, pd.CategoricalDtype):
            entrada[c] = entrada[c].astype(str)
    return np.asarray(modelo.predict(entrada), float)


def montar_simulacao(base: pd.DataFrame, clima: pd.DataFrame) -> pd.DataFrame:
    """Produto município × ciclo × ano de clima: features fixas da safra de referência com o
    bloco climático trocado pelo de cada ano histórico."""
    fixas = base.drop(columns=[c for c in BLOCO_CLIMA if c in base.columns])
    sim = fixas.merge(clima, on=["cd_municipio_ibge", "ciclo"], how="inner", validate="1:m")
    return sim


def simular(safra_ref: int) -> pd.DataFrame:
    base = ler(f"select * from gold.mart_features_risco where safra_inicio = {safra_ref}")
    if base.empty:
        raise SystemExit(f"Sem features para a safra de referência {safra_ref}")
    clima = ler(
        f"""
        select c.cd_municipio_ibge, c.ciclo, c.safra_inicio as safra_clima,
               {", ".join(f"c.{x}" for x in data.NUMERICAS_REAL)},
               c.oni_pre_plantio, c.fase_enso_pre_plantio,
               s.fase_enso_safra
        from gold.fct_clima_municipio_safra c
        join gold.dim_safra s using (safra_inicio)
        where c.flag_ciclo_completo
          and c.safra_inicio between {PRIMEIRA_SAFRA_CLIMA} and {safra_ref - 1}
        """
    )
    sim = data.preparar(montar_simulacao(base, clima))
    log.info("Simulação: %d municípios × ciclos × %d anos de clima = %d linhas",
             len(base), clima["safra_clima"].nunique(), len(sim))  # fmt: skip

    modelo, reg = carregar_bundle(MODELO_TAXA)
    modelo_p90, reg_p90 = carregar_bundle(MODELO_P90)

    saida = pd.DataFrame(
        {
            "cd_municipio_ibge": sim["cd_municipio_ibge"].to_numpy(),
            "ciclo": sim["ciclo"].astype(str).to_numpy(),
            "cultura": sim["cultura"].to_numpy(),
            "safra_referencia": safra_ref,
            "safra_clima": sim["safra_clima"].to_numpy(),
            "fase_enso_clima": sim["fase_enso_safra"].astype(str).to_numpy(),
            "taxa_perda_prevista": prever(modelo, sim),
            "taxa_perda_p90": prever(modelo_p90, sim),
        }
    )
    saida["modelo"] = f"{reg['nome']}@v{reg['versao']}"
    saida["modelo_p90"] = f"{reg_p90['nome']}@v{reg_p90['versao']}"
    saida["dt_score"] = datetime.now(UTC).replace(microsecond=0).isoformat()
    return saida


def gravar(saida: pd.DataFrame, safra_ref: int) -> Path:
    destino = SAIDA / f"safra_ref={safra_ref}" / "part.parquet"
    destino.parent.mkdir(parents=True, exist_ok=True)
    tmp = destino.with_suffix(".parquet.tmp")
    saida.to_parquet(tmp, index=False)
    tmp.replace(destino)  # atômico: o dbt nunca lê arquivo pela metade
    return destino


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--safra-referencia", type=int, default=2025)
    args = parser.parse_args(argv)

    saida = simular(args.safra_referencia)
    destino = gravar(saida, args.safra_referencia)
    log.info("Gravado %s (%d linhas)", destino, len(saida))

    rastreamento.configurar()
    with mlflow.start_run(run_name=f"score-safra-{args.safra_referencia}"):
        mlflow.log_params({"safra_referencia": args.safra_referencia,
                           "modelo": saida["modelo"].iloc[0],
                           "modelo_p90": saida["modelo_p90"].iloc[0],
                           "anos_clima": int(saida["safra_clima"].nunique())})  # fmt: skip
        media = float(saida["taxa_perda_prevista"].mean())
        # previsões que bateram no limite físico [0, 1] do modelo: transparência sobre o corte
        no_teto = int((saida["taxa_perda_prevista"] >= 1.0).sum())
        p90_no_piso = int((saida["taxa_perda_p90"] <= 0.0).sum())
        log.info("Previsões no teto de 100%%: %d; P90 no piso de 0: %d", no_teto, p90_no_piso)
        mlflow.log_metrics(
            {"linhas": len(saida), "taxa_media_simulada": media,
             "previsoes_no_teto": no_teto, "p90_no_piso": p90_no_piso}
        )  # fmt: skip
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
