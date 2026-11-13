"""PAM (IBGE) via API de agregados v3 do SIDRA: área, produção e rendimento por município.

Verificado em 2026-11-13 (metadados e amostra):
- Tabela 1612 (lavouras temporárias, 1974-2025). Produtos (classificação 81): 2713 Soja,
  2711 Milho (total), 2716 Trigo. Variáveis: 109 área plantada (ha), 216 área colhida (ha),
  214 quantidade produzida (t), 112 rendimento médio (kg/ha).
- Tabela 839 (milho 1ª e 2ª safras, 2003-2025): 114253 1ª safra, 114254 2ª safra.
- URL precisa de '|' e '[' codificados. Resposta: lista de variáveis > resultados >
  séries por localidade, com {ano: valor} e valores como texto (símbolos do SIDRA, ex. '-',
  ficam como vieram; a tipagem é na Silver).
- Limite de valores por consulta: as requisições são fatiadas por UF × produto × período.
"""

from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import quote

import httpx
import pandas as pd

from ingestion.http import get_json

BASE_URL = "https://servicodados.ibge.gov.br/api/v3/agregados"
VARIAVEIS = ("109", "216", "214", "112")


@dataclass(frozen=True)
class Consulta:
    tabela: str
    produto: str  # categoria da classificação 81
    primeiro_ano: int


CONSULTAS = (
    Consulta("1612", "2713", 1995),  # soja
    Consulta("1612", "2716", 1995),  # trigo
    Consulta("1612", "2711", 1995),  # milho total (antes de 2003 não há divisão por safra)
    Consulta("839", "114253", 2003),  # milho 1ª safra
    Consulta("839", "114254", 2003),  # milho 2ª safra
)


def build_url(tabela: str, produto: str, anos: list[int], uf_codigo: str) -> str:
    periodos = quote("|".join(str(a) for a in anos), safe="")
    variaveis = quote("|".join(VARIAVEIS), safe="")
    localidades = quote(f"N6[N3[{uf_codigo}]]", safe="")
    classificacao = quote(f"81[{produto}]", safe="")
    return (
        f"{BASE_URL}/{tabela}/periodos/{periodos}/variaveis/{variaveis}"
        f"?localidades={localidades}&classificacao={classificacao}"
    )


def flatten(payload: list[dict], tabela: str) -> pd.DataFrame:
    rows = []
    for var in payload:
        for res in var.get("resultados", []):
            categoria = res["classificacoes"][0]["categoria"]
            produto_id, produto_nome = next(iter(categoria.items()))
            for serie in res.get("series", []):
                loc = serie["localidade"]
                for ano, valor in serie["serie"].items():
                    rows.append(
                        {
                            "tabela": tabela,
                            "variavel_id": str(var["id"]),
                            "variavel": var["variavel"],
                            "unidade": var["unidade"],
                            "produto_id": str(produto_id),
                            "produto": produto_nome,
                            "cd_municipio": str(loc["id"]),
                            "municipio": loc["nome"],
                            "ano": str(ano),
                            "valor": None if valor is None else str(valor),
                        }
                    )
    return pd.DataFrame(rows, dtype=str)


def fetch(
    client: httpx.Client, consulta: Consulta, uf_codigo: str, ultimo_ano: int
) -> pd.DataFrame:
    """Busca em fatias de até 12 anos (respeita o limite de valores por consulta)."""
    anos = list(range(consulta.primeiro_ano, ultimo_ano + 1))
    partes = []
    for i in range(0, len(anos), 12):
        url = build_url(consulta.tabela, consulta.produto, anos[i : i + 12], uf_codigo)
        partes.append(flatten(get_json(client, url), consulta.tabela))
    df = pd.concat(partes, ignore_index=True)
    if df.empty:
        raise RuntimeError(f"SIDRA {consulta}: resposta vazia para UF {uf_codigo}")
    return df
