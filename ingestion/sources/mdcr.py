"""MDCR / SICOR (Banco Central): Matriz de Dados do Crédito Rural, API OData Olinda v2.

Fonte da EXPOSIÇÃO (valor de custeio contratado).

Descoberta verificada em 2026-11-13 ($metadata do serviço SICOR v2 + testes A/B):
- EntitySet `CusteioMunicipioProduto` (tipo TipoResultadoCusteioMunicipioProduto) com 16
  propriedades, todas Edm.String exceto VlCusteio e AreaCusteio (Edm.Decimal).
- Não há contagem de contratos nesse recurso (o recurso por UF, CusteioRegiaoUFProduto,
  tem QtdCusteio e serve para reconciliar totais).
- `$format=json` falha para alguns conjuntos de linhas; `$format=text/csv` funciona.
- O serviço é intermitente: sucesso leva segundos; falha volta em ~0,1 s como HTTP 500
  "Erro desconhecido", e a mesma consulta alterna entre os dois. => retry curto e insistente.
- `$skip` falhou em todas as tentativas (0/6 contra 3/3 sem ele). => não paginamos com
  $skip: particionamos por filtro (cdEstado x AnoEmissao) e pedimos tudo de uma vez.
  Ex.: PR em 2023 = 51.900 linhas numa resposta.
- Espaço precisa ir como %20: '+' é lido literalmente e gera HTTP 400.
- `cdEstado` é um código interno do BCB (ex.: 19 = PR), não o código IBGE da UF.
"""

from __future__ import annotations

import hashlib
import io
import logging
from dataclasses import dataclass
from urllib.parse import quote, urlencode

import httpx
import pandas as pd

from ingestion.http import get_text

log = logging.getLogger(__name__)

ODATA_BASE = "https://olinda.bcb.gov.br/olinda/servico/SICOR/versao/v2/odata"
ENTITY_CUSTEIO_MUNICIPIO = "CusteioMunicipioProduto"

# Propriedades exatamente como no $metadata.
CUSTEIO_MUNICIPIO_COLUMNS = (
    "Municipio", "nomeProduto", "MesEmissao", "AnoEmissao", "cdPrograma", "cdSubPrograma",
    "cdFonteRecurso", "cdTipoSeguro", "cdEstado", "VlCusteio", "cdProduto", "codCadMu",
    "Atividade", "cdModalidade", "codIbge", "AreaCusteio",
)  # fmt: skip

# Recurso agregado por UF: usado só para reconciliar os totais municipais.
ENTITY_CUSTEIO_UF = "CusteioRegiaoUFProduto"
CUSTEIO_UF_COLUMNS = (
    "nomeProduto", "nomeRegiao", "nomeUF", "MesEmissao", "AnoEmissao", "cdPrograma",
    "cdSubPrograma", "cdFonteRecurso", "cdTipoSeguro", "QtdCusteio", "VlCusteio", "Atividade",
    "cdModalidade", "AreaCusteio",
)  # fmt: skip

# Código interno do BCB para a UF. PR=19 confirmado em amostra; SC e RS inferidos de amostras
# (codIbge 42... com cdEstado 25; 43... com 24). A ingestão valida o prefixo do codIbge em
# toda partição, então um mapeamento errado falha alto em vez de gravar a UF errada.
CD_ESTADO_BCB = {"PR": "19", "SC": "25", "RS": "24"}

# Teto por requisição. Uma partição que volte com exatamente esse número de linhas pode
# estar truncada e é tratada como erro (subdividir a partição, ex.: por mês).
DEFAULT_TOP = 200_000

_ERROR_PREFIX = "/*{"  # o Olinda devolve erros como JSON comentado


class PartitionTooLargeError(RuntimeError):
    """A resposta encheu o $top: pode haver linhas faltando."""


def odata_filter_eq(**fields: str) -> str:
    """Filtro OData de igualdade em campos Edm.String, unidos por 'and'.

    >>> odata_filter_eq(cdEstado="19", AnoEmissao="2023")
    "cdEstado eq '19' and AnoEmissao eq '2023'"
    """
    return " and ".join(f"{k} eq '{v.replace(chr(39), chr(39) * 2)}'" for k, v in fields.items())


def build_url(entity: str, *, top: int, odata_filter: str | None = None) -> str:
    """Monta a URL com espaços como %20 e sem $skip (ver docstring do módulo)."""
    params = {"$format": "text/csv", "$top": str(top)}
    if odata_filter:
        params["$filter"] = odata_filter
    return f"{ODATA_BASE}/{entity}?" + urlencode(params, quote_via=quote, safe="$'/")


@dataclass(frozen=True)
class Fetched:
    df: pd.DataFrame
    url: str
    sha256: str


def parse_csv(text: str, columns: tuple[str, ...] = CUSTEIO_MUNICIPIO_COLUMNS) -> pd.DataFrame:
    if text.lstrip().startswith(_ERROR_PREFIX):
        raise RuntimeError(f"Olinda retornou erro com status 200: {text[:200]!r}")
    if not text.strip():
        return pd.DataFrame(columns=list(columns), dtype=str)
    # Bronze: tudo como texto, sem converter '' em NaN; a tipagem fica para a Silver.
    return pd.read_csv(io.StringIO(text), dtype=str, keep_default_na=False)


def fetch_partition(
    client: httpx.Client,
    entity: str,
    *,
    odata_filter: str,
    columns: tuple[str, ...] = CUSTEIO_MUNICIPIO_COLUMNS,
    top: int = DEFAULT_TOP,
    allow_truncated: bool = False,
) -> Fetched:
    """Baixa uma partição inteira numa requisição; falha se ela encher o $top."""
    url = build_url(entity, top=top, odata_filter=odata_filter)
    text = get_text(client, url)
    df = parse_csv(text, columns)
    log.info("%s [%s] -> %d linhas", entity, odata_filter, len(df))
    if len(df) >= top and not allow_truncated:
        raise PartitionTooLargeError(
            f"{entity} [{odata_filter}] retornou {len(df)} linhas = $top; subdivida a partição"
        )
    missing = set(columns) - set(df.columns)
    if missing:
        raise RuntimeError(f"{entity}: colunas ausentes na resposta: {sorted(missing)}")
    return Fetched(df, url, hashlib.sha256(text.encode("utf-8")).hexdigest())
