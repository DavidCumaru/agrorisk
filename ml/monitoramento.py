"""Monitoramento dos dados e do modelo, rodado a cada scoring (DAG score_risco).

    uv run python -m ml.monitoramento [--safra-referencia 2025]

O desempenho real do modelo só é observável 12+ meses depois da colheita (sinistros
maduros). Até lá, o monitoramento se apoia em sinais que existem no dia do scoring:

1. Frescor: idade da última carga de cada fonte Bronze frente à cadência da sua DAG.
2. Deriva das entradas (PSI): features pré-plantio da safra de referência contra as 3
   últimas safras de treino, na mesma população (todos os municípios × ciclos), com limiar
   empírico por feature (ver deriva_features). O clima não entra: nos cenários ele é
   reamostrado da própria história.
3. Domínio: fração das previsões que bateram nos limites físicos [0, 100%] do modelo.
   Crescer é sinal de uso fora da distribuição de treino.
4. Estabilidade do resultado: perda esperada do Sul por cenário contra o snapshot em
   produção. Mudança grande sem troca de modelo ou de safra pede investigação.
5. Backtest com defasagem: quando uma safra posterior ao treino amadurece, mede o modelo
   nela (razão prevista/observada, Gini). Enquanto não amadurece, diz quando amadurecerá.

Saída: data/monitoramento/<id>/relatorio.{json,md} e ultimo.json (copiado para o snapshot
de serving, que a API e o dashboard mostram). Métricas no MLflow. Status "alerta" dispara o
webhook de alertas, mas não falha a DAG: deriva é informação para o analista, não defeito.
"""

from __future__ import annotations

import argparse
import json
import logging
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import duckdb
import mlflow
import numpy as np
import pandas as pd

from ingestion.alerting import enviar_alerta
from ml import data, metrics, rastreamento, score
from servico import snapshot

log = logging.getLogger("ml.monitoramento")
SAIDA = data.DATA_DIR / "monitoramento"
BRONZE_DIR = data.DATA_DIR / "bronze"

ORDEM_STATUS = {"ok": 0, "aguardando": 0, "info": 0, "atencao": 1, "alerta": 2}
LIMIARES_PSI = (0.10, 0.25)  # convenção de mercado em risco de crédito: atenção, alerta
LIMIARES_VARIACAO = (0.25, 0.50)  # |variação| da perda esperada do Sul vs produção
LIMIARES_DOMINIO = (0.005, 0.02)  # fração de previsões no teto de 100%

# Fonte Bronze (caminho do manifest) -> SLA em dias: cadência da DAG + folga.
SLA_DIAS = {
    "psr": 10,  # semanal
    "mdcr/custeio_municipio_produto": 35,  # mensal
    "mdcr/custeio_uf_produto": 35,
    "clima/power_diario": 35,  # dia 10 de cada mês
    "ibge/malha_municipios": 35,
    "zarc/tabua_risco": 35,  # mensal
    "ipca": 35,  # dia 15 de cada mês
    "enso": 35,
    "ibge/municipios": 35,
    "pam": 400,  # anual (outubro e novembro)
    "ibge/bioma": 400,
}


def _pior(status: list[str]) -> str:
    return max(status, key=ORDEM_STATUS.__getitem__, default="ok")


def _por_limiar(valor: float, limiares: tuple[float, float]) -> str:
    return "alerta" if valor >= limiares[1] else "atencao" if valor >= limiares[0] else "ok"


# ------------------------------------------------------------------------------ PSI
def psi_numerico(referencia: pd.Series, atual: pd.Series, bins: int = 10) -> float:
    """PSI com faixas nos decis da referência; nulos formam uma faixa própria (uma fonte que
    passa a vir vazia é deriva, não deve sumir do cálculo)."""
    ref = pd.to_numeric(referencia, errors="coerce").to_numpy(float)
    atu = pd.to_numeric(atual, errors="coerce").to_numpy(float)
    cortes = np.unique(np.nanquantile(ref, np.linspace(0, 1, bins + 1)[1:-1]))
    bordas = np.concatenate([[-np.inf], cortes, [np.inf]])

    def dist(x: np.ndarray) -> np.ndarray:
        cont = np.histogram(x[~np.isnan(x)], bordas)[0]
        return np.append(cont, np.isnan(x).sum()) / len(x)

    return _psi(dist(ref), dist(atu))


def psi_categorico(referencia: pd.Series, atual: pd.Series) -> float:
    ref = referencia.astype(object).fillna("<nulo>").astype(str).value_counts(normalize=True)
    atu = atual.astype(object).fillna("<nulo>").astype(str).value_counts(normalize=True)
    cats = ref.index.union(atu.index)
    return _psi(
        ref.reindex(cats, fill_value=0).to_numpy(), atu.reindex(cats, fill_value=0).to_numpy()
    )


def _psi(p: np.ndarray, q: np.ndarray, eps: float = 1e-4) -> float:
    p, q = np.clip(p, eps, None), np.clip(q, eps, None)
    return float(np.sum((q - p) * np.log(q / p)))


def psi_por_feature(
    referencia: pd.DataFrame, atual: pd.DataFrame, numericas: list[str], categoricas: list[str]
) -> dict[str, float]:
    return {c: psi_numerico(referencia[c], atual[c]) for c in numericas} | {
        c: psi_categorico(referencia[c], atual[c]) for c in categoricas
    }


def deriva_features(
    mart: pd.DataFrame,
    safra_ref: int,
    safras_treino: tuple[int, int],
    numericas: list[str],
    categoricas: list[str],
    *,
    janela: int = 3,
) -> pd.DataFrame:
    """PSI da safra de referência contra as `janela` últimas safras de treino.

    Referência recente, e não o treino inteiro: as features de histórico acumulam passado
    (em 2006 quase não havia histórico), então contra 2006-2023 tudo "deriva" por construção.
    E algumas variáveis mudam muito todo ano mesmo assim (o histórico da UF tem ~20 valores
    por safra e muda de nível a cada safra ruim). Por isso cada feature tem um limiar
    empírico: o P90 do PSI "safra t vs as `janela` anteriores" dentro do treino. O status só
    sobe quando o PSI passa do limiar convencional E do que é normal para a feature."""
    primeira, ultima = safras_treino

    def janela_ate(t: int) -> pd.DataFrame:
        return mart[mart["safra_inicio"].between(t - janela, t - 1)]

    atual = psi_por_feature(
        janela_ate(ultima + 1), mart[mart["safra_inicio"] == safra_ref], numericas, categoricas
    )
    historico = pd.DataFrame(
        [
            psi_por_feature(janela_ate(t), mart[mart["safra_inicio"] == t], numericas, categoricas)
            for t in range(primeira + janela, ultima + 1)
        ]
    )
    df = pd.DataFrame(
        {
            "feature": list(atual),
            "tipo": ["numerica" if c in numericas else "categorica" for c in atual],
            "psi": list(atual.values()),
            "psi_tipico_p90": [float(historico[c].quantile(0.9)) for c in atual],
        }
    )
    acima = df["psi"] > df["psi_tipico_p90"]
    df["status"] = np.where(acima, df["psi"].map(lambda v: _por_limiar(v, LIMIARES_PSI)), "ok")
    return df.sort_values("psi", ascending=False).reset_index(drop=True)


# -------------------------------------------------------------------------- frescor
def frescor_bronze(
    bronze_dir: Path = BRONZE_DIR, agora: datetime | None = None, sla: dict[str, int] = SLA_DIAS
) -> pd.DataFrame:
    """Última carga registrada (manifest) de cada fonte, contra o SLA."""
    agora = agora or datetime.now(UTC)
    linhas = []
    for fonte, sla_dias in sla.items():
        arq = bronze_dir / fonte / "_manifest.json"
        if not arq.exists():
            linhas.append(
                {
                    "fonte": fonte,
                    "ultima_carga": None,
                    "idade_dias": None,
                    "sla_dias": sla_dias,
                    "status": "alerta",
                }
            )
            continue
        registros = json.loads(arq.read_text(encoding="utf-8")).values()
        ultima = max(datetime.fromisoformat(r["recorded_at"]) for r in registros)
        idade = (agora - ultima).total_seconds() / 86400
        status = "ok" if idade <= sla_dias else "alerta" if idade > 2 * sla_dias else "atencao"
        linhas.append(
            {
                "fonte": fonte,
                "ultima_carga": ultima.isoformat(),
                "idade_dias": round(idade, 1),
                "sla_dias": sla_dias,
                "status": status,
            }
        )
    return pd.DataFrame(linhas)


# --------------------------------------------------------------------- estabilidade
def variacao_vs_producao(
    atual: pd.DataFrame, producao: pd.DataFrame | None, mesmo_modelo: bool = True
) -> pd.DataFrame:
    """Perda esperada do Sul (todas as culturas) por cenário: novo resultado vs produção."""
    colunas = ["cenario", "perda_atual", "perda_producao", "variacao", "status"]
    if producao is None or producao.empty:
        return pd.DataFrame(columns=colunas)
    sel = ["cenario", "perda_esperada_bruta", "safra_referencia"]
    a = atual.loc[(atual.nivel == "SUL") & (atual.cultura == "todas"), sel]
    p = producao.loc[(producao.nivel == "SUL") & (producao.cultura == "todas"), sel]
    m = a.merge(p, on="cenario", suffixes=("_atual", "_producao"))
    m["variacao"] = m["perda_esperada_bruta_atual"] / m["perda_esperada_bruta_producao"] - 1
    mudou_contexto = (m["safra_referencia_atual"] != m["safra_referencia_producao"]) | (
        not mesmo_modelo
    )
    m["status"] = np.where(
        mudou_contexto, "info", m["variacao"].abs().map(lambda v: _por_limiar(v, LIMIARES_VARIACAO))
    )
    return m.rename(
        columns={
            "perda_esperada_bruta_atual": "perda_atual",
            "perda_esperada_bruta_producao": "perda_producao",
        }
    )[colunas]


# -------------------------------------------------------------------------- domínio
def dominio(simulacao: pd.DataFrame) -> dict[str, Any]:
    n = len(simulacao)
    teto = int((simulacao["taxa_perda_prevista"] >= 1.0).sum())
    piso_p90 = int((simulacao["taxa_perda_p90"] <= 0.0).sum())
    fracao = teto / n if n else 0.0
    return {
        "simulacoes": n,
        "no_teto": teto,
        "fracao_no_teto": fracao,
        "p90_no_piso": piso_p90,
        "status": _por_limiar(fracao, LIMIARES_DOMINIO),
    }


# ------------------------------------------------------------------------- backtest
def safra_max_treino(registro: dict[str, Any]) -> int:
    """Última safra de treino, do registro.json do bundle (parâmetro 'safras' = 'AAAA-AAAA')."""
    return int(registro["parametros_treino"]["safras"].split("-")[1])


def backtest(
    mart: pd.DataFrame, ultima_treino: int, modelos: dict[str, Any] | None = None
) -> dict[str, Any]:
    """Métricas nas safras maduras posteriores ao treino; sem elas, quando haverá."""
    novas = mart[(mart["safra_inicio"] > ultima_treino) & mart["flag_alvo_maduro"]]
    novas = novas[novas[data.PESO] > 0]
    if novas.empty:
        proxima = mart[mart["safra_inicio"] == ultima_treino + 1]
        corte = proxima["dt_corte_psr"].max() if not proxima.empty else None
        madura = (
            (pd.Timestamp(proxima["dt_fim_ciclo"].max()) + pd.Timedelta(days=365)).date()
            if not proxima.empty
            else None
        )
        return {
            "status": "aguardando",
            "ultima_safra_treino": ultima_treino,
            "proxima_safra": ultima_treino + 1,
            "corte_psr_atual": str(pd.Timestamp(corte).date()) if corte is not None else None,
            "madura_com_corte_psr_a_partir_de": str(madura) if madura else None,
            "mensagem": (
                f"Safra {ultima_treino + 1}/{str(ultima_treino + 2)[-2:]} ainda sem sinistros "
                f"maduros: precisa de uma base do PSR com corte a partir de {madura}."
            ),
        }
    if modelos is None:
        raise ValueError("há safras maduras novas: passe os modelos para o backtest")
    resultados = []
    for safra, g in novas.groupby("safra_inicio"):
        linha: dict[str, Any] = {"safra": int(safra), "celulas": len(g)}
        for nome, modelo in modelos.items():
            res = metrics.resumo(g[data.ALVO], score.prever(modelo, g), g[data.PESO])
            linha |= {f"{nome}_{k}": v for k, v in res.items()}
        resultados.append(linha)
    razoes = [v for r in resultados for k, v in r.items() if k.endswith("razao_prev_obs")]
    status = "alerta" if any(r < 0.5 or r > 2 for r in razoes) else "ok"
    return {"status": status, "ultima_safra_treino": ultima_treino, "safras": resultados}


# ------------------------------------------------------------------------- relatório
def _ler(consulta: str) -> pd.DataFrame:
    con = duckdb.connect(str(data.DB_PATH), read_only=True)
    try:
        return con.sql(consulta).df()
    finally:
        con.close()


def _agregado_producao() -> tuple[pd.DataFrame | None, str | None]:
    """risco_agregado e modelo do snapshot hoje em produção (antes de publicar o novo)."""
    sid = snapshot.versao_atual()
    if sid is None:
        return None, None
    d = snapshot.diretorio(sid)
    manifest = json.loads((d / "manifest.json").read_text(encoding="utf-8"))
    return pd.read_parquet(d / "risco_agregado.parquet"), manifest.get("modelo")


def montar_relatorio(safra_ref: int, agora: datetime | None = None) -> dict[str, Any]:
    agora = agora or datetime.now(UTC)
    _, reg = score.carregar_bundle(score.MODELO_TAXA)
    ultima_treino = safra_max_treino(reg)

    mart = data.preparar(_ler("select * from gold.mart_features_risco"))
    num = [c for c in data.NUMERICAS_PRE if c not in data.ANUAIS]
    cat = [c for c in data.CATEGORICAS_PRE if c not in data.ANUAIS]
    primeira = int(reg["parametros_treino"]["safras"].split("-")[0])
    deriva = deriva_features(mart, safra_ref, (primeira, ultima_treino), num, cat)

    simulacao = _ler(
        "select taxa_perda_prevista, taxa_perda_p90, modelo from gold.fct_score_simulacao "
        f"where safra_referencia = {safra_ref}"
    )
    modelo_atual = str(simulacao["modelo"].iloc[0]) if not simulacao.empty else None
    agregado = _ler("select * from gold.mart_risco_agregado")
    producao, modelo_producao = _agregado_producao()
    variacao = variacao_vs_producao(agregado, producao, modelo_producao in (None, modelo_atual))

    maduras_novas = mart[(mart["safra_inicio"] > ultima_treino) & mart["flag_alvo_maduro"]]
    modelos = None
    if not maduras_novas.empty:
        modelos = {
            "pre_safra": score.carregar_bundle("agrorisk_taxa_perda_pre_safra")[0],
            "clima": score.carregar_bundle(score.MODELO_TAXA)[0],
        }
    bt = backtest(mart, ultima_treino, modelos)
    frescor = frescor_bronze(agora=agora)
    dom = dominio(simulacao)

    secoes = {
        "frescor": _pior(frescor["status"].tolist()),
        "deriva": _pior(deriva["status"].tolist()),
        "dominio": dom["status"],
        "estabilidade": _pior(variacao["status"].tolist()),
        "backtest": bt["status"],
    }
    alertas = (
        [
            f"fonte {r.fonte}: {r.idade_dias} dias sem carga (SLA {r.sla_dias})"
            for r in frescor.itertuples()
            if r.status != "ok"
        ]
        + [
            f"deriva em {r.feature}: PSI {r.psi:.2f}"
            for r in deriva.itertuples()
            if r.status != "ok"
        ]
        + [
            f"perda esperada {r.cenario}: {r.variacao:+.0%} vs produção"
            for r in variacao.itertuples()
            if r.status in ("atencao", "alerta")
        ]
    )
    if dom["status"] != "ok":
        alertas.append(f"{dom['fracao_no_teto']:.2%} das previsões no teto de 100%")
    return {
        "id": agora.strftime("%Y%m%dT%H%M%SZ"),
        "gerado_em": agora.replace(microsecond=0).isoformat(),
        "safra_referencia": safra_ref,
        "modelo": modelo_atual,
        "modelo_producao": modelo_producao,
        "status": _pior(list(secoes.values())),
        "secoes": secoes,
        "alertas": alertas,
        "frescor": frescor.to_dict("records"),
        "deriva": deriva.to_dict("records"),
        "dominio": dom,
        "estabilidade": variacao.to_dict("records"),
        "backtest": bt,
    }


def para_markdown(rel: dict[str, Any]) -> str:
    def tabela(registros: list[dict], fmt: dict[str, str] | None = None) -> str:
        if not registros:
            return "_sem dados_\n"
        df = pd.DataFrame(registros)
        for col, f in (fmt or {}).items():
            if col in df:
                df[col] = df[col].map(lambda v, f=f: "" if pd.isna(v) else format(v, f))
        return df.to_markdown(index=False) + "\n"

    secoes = "\n".join(f"| {k} | {v} |" for k, v in rel["secoes"].items())
    alertas = "\n".join(f"- {a}" for a in rel["alertas"]) or "- nenhum"
    bt = rel["backtest"]
    fmt_deriva = {"psi": ".3f", "psi_tipico_p90": ".3f"}
    fmt_estab = {"perda_atual": ",.0f", "perda_producao": ",.0f", "variacao": "+.1%"}
    return (
        f"# Monitoramento — {rel['gerado_em']}\n\n"
        f"Safra de referência {rel['safra_referencia']} · modelo `{rel['modelo']}` · "
        f"**status: {rel['status']}**\n\n| seção | status |\n|---|---|\n{secoes}\n\n"
        f"## Alertas\n{alertas}\n\n"
        f"## Frescor das fontes\n{tabela(rel['frescor'])}\n"
        "## Deriva das features pré-plantio (PSI vs as 3 últimas safras de treino)\n"
        "`psi_tipico_p90`: P90 do PSI de uma safra contra as 3 anteriores, dentro do treino.\n\n"
        f"{tabela(rel['deriva'], fmt_deriva)}\n"
        f"## Domínio\n{tabela([rel['dominio']], {'fracao_no_teto': '.4%'})}\n"
        "## Estabilidade vs produção (Sul, todas as culturas)\n"
        f"{tabela(rel['estabilidade'], fmt_estab)}\n"
        "## Backtest com defasagem\n"
        + (bt.get("mensagem", "") + "\n" if bt["status"] == "aguardando" else tabela(bt["safras"]))
    )


def gravar(rel: dict[str, Any], raiz: Path = SAIDA) -> Path:
    destino = raiz / rel["id"]
    destino.mkdir(parents=True, exist_ok=True)
    texto = json.dumps(rel, ensure_ascii=False, indent=2, default=str)
    (destino / "relatorio.json").write_text(texto, encoding="utf-8")
    (destino / "relatorio.md").write_text(para_markdown(rel), encoding="utf-8")
    tmp = raiz / "ultimo.json.tmp"
    tmp.write_text(texto, encoding="utf-8")
    tmp.replace(raiz / "ultimo.json")
    return destino


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--safra-referencia", type=int, default=2025)
    args = parser.parse_args(argv)

    rel = montar_relatorio(args.safra_referencia)
    destino = gravar(rel)
    log.info("monitoramento %s: status %s (%s)", rel["id"], rel["status"], rel["secoes"])
    for a in rel["alertas"]:
        log.warning(a)

    rastreamento.configurar()
    with mlflow.start_run(run_name=f"monitoramento-safra-{args.safra_referencia}"):
        mlflow.log_params({"safra_referencia": args.safra_referencia, "modelo": rel["modelo"]})
        mlflow.log_metrics(
            {
                "psi_max": max(d["psi"] for d in rel["deriva"]),
                "features_com_deriva": sum(d["status"] != "ok" for d in rel["deriva"]),
                "fracao_no_teto": rel["dominio"]["fracao_no_teto"],
                "fontes_atrasadas": sum(f["status"] != "ok" for f in rel["frescor"]),
                "n_alertas": len(rel["alertas"]),
            }
        )
        try:
            mlflow.log_artifacts(str(destino), artifact_path="monitoramento")
        except OSError as exc:
            # O experimento foi criado no host (artifact_location com caminho do Windows), que
            # o container não grava. As métricas já foram; o relatório fica em data/.
            log.warning("artefatos não enviados ao MLflow (%s); relatório em %s", exc, destino)

    if rel["status"] == "alerta":
        enviar_alerta(
            f":warning: AgroRisk monitoramento em ALERTA (safra {args.safra_referencia}): "
            + "; ".join(rel["alertas"][:5])
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
