"""Pipelines Bronze da Fase 3: produção agrícola municipal (PAM/SIDRA) e bioma (IBGE).

São as variáveis "estruturais" do município: produtividade (nível, tendência, volatilidade),
área plantada e bioma. Mudam devagar (anuais), então a carga é completa a cada execução.
"""

from __future__ import annotations

import logging
from datetime import date

from ingestion import config
from ingestion.bronze import Manifest, PartitionResult, utc_now_iso
from ingestion.http import get_text, make_client
from ingestion.pipelines import _write_df
from ingestion.sources import ibge, sidra_pam

log = logging.getLogger(__name__)


def ingest_pam(
    ufs: tuple[str, ...] = config.UFS_ESCOPO, ultimo_ano: int | None = None
) -> list[PartitionResult]:
    """Uma partição por tabela × produto × UF. A PAM do ano y sai por volta de setembro de y+1."""
    ultimo_ano = ultimo_ano or date.today().year - 1
    manifest = Manifest(config.BRONZE_DIR / "pam")
    results = []
    with make_client(timeout_s=180) as client:
        for c in sidra_pam.CONSULTAS:
            for uf in ufs:
                df = sidra_pam.fetch(client, c, config.UF_CODIGO_IBGE[uf], ultimo_ano)
                partition = f"tabela={c.tabela}/produto={c.produto}/uf={uf}"
                dest = config.BRONZE_DIR / "pam" / partition / "part.parquet"
                meta = {
                    "_source": f"ibge_sidra_{c.tabela}",
                    "_source_url": sidra_pam.build_url(
                        c.tabela, c.produto, [c.primeiro_ano, ultimo_ano], config.UF_CODIGO_IBGE[uf]
                    ),
                    "_file_sha256": None,
                    "_extracted_at": utc_now_iso(),
                }
                r = PartitionResult("pam", partition, str(dest), _write_df(df, dest, meta))
                manifest.record(r)
                results.append(r)
                log.info("PAM %s: %d linhas", partition, r.rows)
    return results


def ingest_bioma() -> PartitionResult:
    with make_client(timeout_s=60) as client:
        df = ibge.parse_bioma(get_text(client, ibge.BIOMA_URL))
    dest = config.BRONZE_DIR / "ibge" / "bioma" / "part.parquet"
    meta = {
        "_source": "ibge_bioma_predominante_2024",
        "_source_url": ibge.BIOMA_URL,
        "_file_sha256": None,
        "_extracted_at": utc_now_iso(),
    }
    result = PartitionResult("bioma", "bioma", str(dest), _write_df(df, dest, meta))
    Manifest(config.BRONZE_DIR / "ibge" / "bioma").record(result)
    return result
