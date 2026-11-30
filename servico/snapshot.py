"""Publica o snapshot de serving: cópia versionada e validada da Gold de risco.

    uv run python -m servico.snapshot [--manter 3]

Por que um snapshot, e não a API lendo o DuckDB: o DuckDB não aceita um processo escrevendo
enquanto outro tem o arquivo aberto. Uma API lendo o banco travaria o `dbt build` (ou o
contrário). O snapshot desacopla os dois lados:

- data/serving/v=<id>/: Parquet das tabelas servidas, malha simplificada, relatório de
  monitoramento e manifest.json (versão do modelo, safra, contagens);
- data/serving/ATUAL: id do snapshot servido, trocado de forma atômica (os.replace). Quem lê
  sempre vê um snapshot inteiro, nunca um pela metade;
- rollback = escrever um id anterior em ATUAL. Os últimos N ficam guardados.

Antes de trocar o ponteiro, o snapshot passa por validações (quality gate): se falhar, a
versão anterior continua no ar.
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import shutil
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import duckdb
import pandas as pd
from shapely import orient_polygons
from shapely.geometry import mapping, shape

from servico import config

log = logging.getLogger("servico.snapshot")

# Tabela servida -> consulta na Gold. O decimal da fração de seguro vira double no Parquet.
TABELAS = {
    "risco_cenarios": (
        "select * replace (fracao_mitigada_seguro::double as fracao_mitigada_seguro) "
        "from gold.mart_risco_cenarios"
    ),
    "risco_agregado": (
        "select * replace (fracao_mitigada_seguro::double as fracao_mitigada_seguro) "
        "from gold.mart_risco_agregado"
    ),
    "cenarios": "select * from gold.dim_cenario order by ordem",
}
CONSULTA_MODELO = """
    select any_value(modelo) as modelo, any_value(modelo_p90) as modelo_p90,
           max(dt_score) as dt_score
    from gold.fct_score_simulacao
"""


class SnapshotInvalido(RuntimeError):
    """O snapshot não passou nas validações; o ponteiro não foi trocado."""


# ---------------------------------------------------------------------------- leitura
def versao_atual(raiz: Path = config.SERVING_DIR) -> str | None:
    """Id do snapshot servido, ou None se não há (ou se o ponteiro aponta para o vazio)."""
    ponteiro = raiz / config.PONTEIRO
    if not ponteiro.exists():
        return None
    sid = ponteiro.read_text(encoding="utf-8").strip()
    return sid if diretorio(sid, raiz).is_dir() else None


def diretorio(sid: str, raiz: Path = config.SERVING_DIR) -> Path:
    return raiz / f"{config.PREFIXO_VERSAO}{sid}"


def listar_versoes(raiz: Path = config.SERVING_DIR) -> list[str]:
    """Ids publicados, do mais antigo para o mais novo (o id é um timestamp ordenável)."""
    if not raiz.exists():
        return []
    prefixo = config.PREFIXO_VERSAO
    return sorted(
        p.name[len(prefixo) :] for p in raiz.iterdir() if p.is_dir() and p.name.startswith(prefixo)
    )


def versao_anterior(raiz: Path = config.SERVING_DIR) -> str | None:
    """O snapshot publicado imediatamente antes do atual (para comparação e rollback)."""
    atual = versao_atual(raiz)
    anteriores = [v for v in listar_versoes(raiz) if atual is None or v < atual]
    return anteriores[-1] if anteriores else None


# ------------------------------------------------------------------------ construção
def ler_gold(db_path: Path = config.DB_PATH) -> tuple[dict[str, pd.DataFrame], dict[str, Any]]:
    con = duckdb.connect(str(db_path), read_only=True)
    try:
        tabelas = {nome: con.sql(sql).df() for nome, sql in TABELAS.items()}
        modelo = con.sql(CONSULTA_MODELO).df().iloc[0].to_dict()
    finally:
        con.close()
    modelo["dt_score"] = pd.Timestamp(modelo["dt_score"]).isoformat()
    return tabelas, modelo


def validar(tabelas: dict[str, pd.DataFrame]) -> list[str]:
    """Problemas que impedem a publicação (lista vazia = ok)."""
    problemas: list[str] = []
    rc, ag, cen = tabelas["risco_cenarios"], tabelas["risco_agregado"], tabelas["cenarios"]
    esperados = set(config.CENARIOS)
    if set(cen["cenario"]) != esperados:
        problemas.append(f"dim_cenario com {sorted(set(cen['cenario']))}")
    if rc.empty:
        return [*problemas, "risco_cenarios vazio"]
    if set(rc["cenario"]) != esperados:
        problemas.append(f"risco_cenarios com cenários {sorted(set(rc['cenario']))}")
    por_celula = rc.groupby(["cd_municipio_ibge", "cultura"])["cenario"].nunique()
    incompletas = int((por_celula != len(esperados)).sum())
    if incompletas:
        problemas.append(f"{incompletas} município × cultura sem os 4 cenários")
    if rc.duplicated(["cd_municipio_ibge", "cultura", "cenario"]).any():
        problemas.append("município × cultura × cenário duplicado")
    if rc["safra_referencia"].nunique() != 1:
        problemas.append("mais de uma safra de referência")
    taxa = rc["taxa_perda_esperada"]
    if taxa.isna().any() or (taxa < 0).any() or (taxa > 1).any():
        problemas.append("taxa_perda_esperada nula ou fora de [0, 1]")
    if rc["perda_esperada_bruta"].isna().any():
        problemas.append("perda_esperada_bruta nula")
    sul = ag[(ag["nivel"] == "SUL") & (ag["cultura"] == "todas")]
    if set(sul["cenario"]) != esperados:
        problemas.append("risco_agregado sem SUL × todas em algum cenário")
    else:
        exp_sul = float(sul.loc[sul["cenario"] == "base", "exposicao_real"].iloc[0])
        exp_mun = float(rc.loc[rc["cenario"] == "base", "exposicao_real"].sum())
        if abs(exp_sul - exp_mun) > 1e-6 * max(exp_mun, 1.0):
            problemas.append(f"exposição do Sul ({exp_sul:,.0f}) ≠ soma municipal ({exp_mun:,.0f})")
    return problemas


def simplificar_malha(
    malhas_dir: Path = config.MALHAS_DIR, tolerancia_graus: float = 0.005
) -> dict | None:
    """Malha municipal das UFs do escopo, simplificada (~500 m) e com 4 casas decimais.

    Reduz o GeoJSON de ~2 MB para algumas centenas de kB: o mapa do dashboard carrega rápido.
    Sem a malha (ingestão `ibge_malha` não rodou), o snapshot sai sem mapa."""
    arquivos = sorted(malhas_dir.glob("malha_*.geojson"))
    if not arquivos:
        return None
    features = []
    for arq in arquivos:
        for f in json.loads(arq.read_text(encoding="utf-8"))["features"]:
            geom = shape(f["geometry"]).simplify(tolerancia_graus, preserve_topology=True)
            # O IBGE entrega o anel externo anti-horário (padrão GeoJSON), mas o Plotly usa
            # d3-geo, que lê anti-horário como "o globo menos o município" e pinta tudo.
            geom = orient_polygons(geom, exterior_cw=True)
            features.append(
                {
                    "type": "Feature",
                    "properties": {"cd_municipio_ibge": str(f["properties"]["codarea"])},
                    "geometry": _arredondar(mapping(geom)),
                }
            )
    return {"type": "FeatureCollection", "features": features}


def _arredondar(geom: dict, casas: int = 4) -> dict:
    def r(c: Any) -> Any:
        if isinstance(c, (list, tuple)) and c and isinstance(c[0], (int, float)):
            return [round(float(x), casas) for x in c]
        return [r(x) for x in c]

    return {"type": geom["type"], "coordinates": r(geom["coordinates"])}


def ultimo_monitoramento(monit_dir: Path = config.MONITORAMENTO_DIR) -> dict | None:
    arq = monit_dir / "ultimo.json"
    return json.loads(arq.read_text(encoding="utf-8")) if arq.exists() else None


# -------------------------------------------------------------------------- publicação
def publicar(
    tabelas: dict[str, pd.DataFrame],
    modelo: dict[str, Any],
    *,
    geometria: dict | None = None,
    monitoramento: dict | None = None,
    raiz: Path = config.SERVING_DIR,
    agora: datetime | None = None,
) -> str:
    """Valida, grava a nova versão e troca o ponteiro. Retorna o id publicado."""
    problemas = validar(tabelas)
    if problemas:
        raise SnapshotInvalido("; ".join(problemas))
    agora = agora or datetime.now(UTC)
    sid = agora.strftime("%Y%m%dT%H%M%SZ")
    destino = diretorio(sid, raiz)
    if destino.exists():
        raise FileExistsError(f"snapshot {sid} já existe")
    tmp = raiz / f".tmp-{sid}"
    if tmp.exists():
        shutil.rmtree(tmp)
    tmp.mkdir(parents=True)

    for nome, df in tabelas.items():
        df.to_parquet(tmp / f"{nome}.parquet", index=False)
    if geometria is not None:
        (tmp / "municipios.geojson").write_text(json.dumps(geometria), encoding="utf-8")
    if monitoramento is not None:
        (tmp / "monitoramento.json").write_text(
            json.dumps(monitoramento, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    rc = tabelas["risco_cenarios"]
    manifest = {
        "snapshot_id": sid,
        "gerado_em": agora.replace(microsecond=0).isoformat(),
        "safra_referencia": int(rc["safra_referencia"].iloc[0]),
        "fracao_mitigada_seguro": float(rc["fracao_mitigada_seguro"].iloc[0]),
        **{k: (None if pd.isna(v) else v) for k, v in modelo.items()},
        "linhas": {nome: len(df) for nome, df in tabelas.items()},
        "geometria": geometria is not None,
        "monitoramento_status": (monitoramento or {}).get("status"),
    }
    (tmp / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    tmp.rename(destino)  # diretório completo antes de ficar visível

    ponteiro_tmp = raiz / f"{config.PONTEIRO}.tmp"
    ponteiro_tmp.write_text(sid, encoding="utf-8")
    os.replace(ponteiro_tmp, raiz / config.PONTEIRO)  # troca atômica
    log.info("snapshot %s publicado (%s)", sid, manifest["linhas"])
    return sid


def limpar(raiz: Path = config.SERVING_DIR, manter: int = config.VERSOES_MANTIDAS) -> list[str]:
    """Apaga as versões mais antigas além das `manter` últimas (nunca a atual)."""
    atual = versao_atual(raiz)
    versoes = listar_versoes(raiz)
    apagar = [v for v in versoes[: max(len(versoes) - manter, 0)] if v != atual]
    for v in apagar:
        shutil.rmtree(diretorio(v, raiz))
    return apagar


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--manter", type=int, default=config.VERSOES_MANTIDAS)
    args = parser.parse_args(argv)
    tabelas, modelo = ler_gold()
    sid = publicar(
        tabelas, modelo, geometria=simplificar_malha(), monitoramento=ultimo_monitoramento()
    )
    removidos = limpar(manter=args.manter)
    log.info("servindo %s; removidos: %s", sid, removidos or "nenhum")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
