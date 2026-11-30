"""Acesso ao snapshot servido. Uma instância por processo (API ou dashboard).

A cada consulta, compara o id do ponteiro ATUAL com o carregado (uma leitura de arquivo de
poucos bytes): quando a DAG publica um snapshot novo, a próxima consulta já o usa, sem
reiniciar o serviço. A troca é de um objeto imutável inteiro, sob lock: uma requisição nunca
mistura tabelas de dois snapshots.
"""

from __future__ import annotations

import json
import threading
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd

from servico import config, decisao, snapshot


class SnapshotIndisponivel(RuntimeError):
    """Nenhum snapshot publicado ainda."""


class NaoEncontrado(KeyError):
    """Município (ou combinação) inexistente no snapshot."""


@dataclass(frozen=True)
class _Dados:
    sid: str
    manifest: dict[str, Any]
    risco: pd.DataFrame
    agregado: pd.DataFrame
    cenarios: pd.DataFrame
    municipios: pd.DataFrame
    geometria: dict | None
    monitoramento: dict | None


def _sem_acento(texto: str) -> str:
    nfkd = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in nfkd if not unicodedata.combining(c)).casefold()


def _carregar(raiz: Path, sid: str) -> _Dados:
    d = snapshot.diretorio(sid, raiz)
    risco = pd.read_parquet(d / "risco_cenarios.parquet")
    risco["cd_municipio_ibge"] = risco["cd_municipio_ibge"].astype(str)
    municipios = (
        risco[["cd_municipio_ibge", "nm_municipio", "uf", "nm_mesorregiao", "bioma"]]
        .drop_duplicates("cd_municipio_ibge")
        .sort_values(["uf", "nm_municipio"])
        .reset_index(drop=True)
    )
    municipios["_busca"] = municipios["nm_municipio"].map(_sem_acento)
    geo, monit = d / "municipios.geojson", d / "monitoramento.json"
    return _Dados(
        sid=sid,
        manifest=json.loads((d / "manifest.json").read_text(encoding="utf-8")),
        risco=risco,
        agregado=pd.read_parquet(d / "risco_agregado.parquet"),
        cenarios=pd.read_parquet(d / "cenarios.parquet"),
        municipios=municipios,
        geometria=json.loads(geo.read_text(encoding="utf-8")) if geo.exists() else None,
        monitoramento=json.loads(monit.read_text(encoding="utf-8")) if monit.exists() else None,
    )


class Repositorio:
    def __init__(self, raiz: Path | None = None) -> None:
        self.raiz = raiz or config.SERVING_DIR
        self._dados: _Dados | None = None
        self._lock = threading.Lock()

    # ------------------------------------------------------------------ snapshot
    def dados(self) -> _Dados:
        sid = snapshot.versao_atual(self.raiz)
        if sid is None:
            raise SnapshotIndisponivel(f"nenhum snapshot em {self.raiz}")
        atual = self._dados
        if atual is not None and atual.sid == sid:
            return atual
        with self._lock:
            if self._dados is None or self._dados.sid != sid:
                self._dados = _carregar(self.raiz, sid)
            return self._dados

    def manifest(self) -> dict[str, Any]:
        return self.dados().manifest

    def monitoramento(self) -> dict | None:
        return self.dados().monitoramento

    def geometria(self) -> dict | None:
        return self.dados().geometria

    # ------------------------------------------------------------------ consultas
    def cenarios(self) -> pd.DataFrame:
        return self.dados().cenarios

    def municipios(
        self, busca: str | None = None, uf: str | None = None, limite: int | None = None
    ) -> pd.DataFrame:
        m = self.dados().municipios
        if uf:
            m = m[m["uf"] == uf]
        if busca:
            m = m[m["_busca"].str.contains(_sem_acento(busca), regex=False)]
        m = m.drop(columns="_busca")
        return m.head(limite) if limite else m

    def municipio(self, cd: str) -> pd.Series:
        m = self.dados().municipios
        linha = m[m["cd_municipio_ibge"] == cd]
        if linha.empty:
            raise NaoEncontrado(cd)
        return linha.iloc[0].drop("_busca")

    def risco_municipio(self, cd: str, cultura: str | None = None) -> pd.DataFrame:
        self.municipio(cd)  # 404 explícito para município inexistente
        r = self.dados().risco
        r = r[r["cd_municipio_ibge"] == cd]
        if cultura:
            r = r[r["cultura"] == cultura]
        return r.sort_values(["cultura", "ordem_cenario"])

    def risco_carteira(self, nivel: str = "SUL", cultura: str = "todas") -> pd.DataFrame:
        a = self.dados().agregado
        a = a[(a["nivel"] == nivel) & (a["cultura"] == cultura)]
        ordem = self.cenarios().set_index("cenario")["ordem"]
        return a.assign(_o=a["cenario"].map(ordem)).sort_values("_o").drop(columns="_o")

    def risco_por_municipio(self, cenario: str, cultura: str = "todas") -> pd.DataFrame:
        """Uma linha por município no cenário; 'todas' soma as culturas (taxa = perda/exposição)."""
        r = self.dados().risco
        r = r[r["cenario"] == cenario]
        if cultura != "todas":
            return r[r["cultura"] == cultura].copy()
        chaves = ["cd_municipio_ibge", "nm_municipio", "uf", "nm_mesorregiao", "bioma"]
        g = r.groupby(chaves, as_index=False)[
            ["exposicao_real", "perda_esperada_bruta", "perda_esperada_liquida",
             "perda_esperada_p90_modelo"]
        ].sum()  # fmt: skip
        g["taxa_perda_esperada"] = (g["perda_esperada_bruta"] / g["exposicao_real"]).where(
            g["exposicao_real"] > 0
        )
        g["cultura"] = "todas"
        return g

    def ranking(
        self, cenario: str, cultura: str = "todas", uf: str | None = None, limite: int = 20
    ) -> pd.DataFrame:
        r = self.risco_por_municipio(cenario, cultura)
        r = r[r["exposicao_real"] > 0]
        if uf:
            r = r[r["uf"] == uf]
        r = r.sort_values("perda_esperada_bruta", ascending=False).head(limite)
        return r.assign(posicao=range(1, len(r) + 1))

    def taxas_base(self, cultura: str) -> pd.Series:
        r = self.dados().risco
        sel = (r["cenario"] == "base") & (r["cultura"] == cultura) & (r["exposicao_real"] > 0)
        return r.loc[sel, "taxa_perda_esperada"]

    def avaliar_operacao(
        self, cd: str, cultura: str, valor_credito: float, fracao_mitigada_seguro: float
    ) -> decisao.Avaliacao:
        linhas = self.risco_municipio(cd, cultura)
        if linhas.empty:
            raise NaoEncontrado(f"{cd} × {cultura}")
        return decisao.avaliar_operacao(
            linhas, valor_credito, fracao_mitigada_seguro, self.taxas_base(cultura)
        )
