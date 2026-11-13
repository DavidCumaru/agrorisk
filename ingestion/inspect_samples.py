"""Baixa amostras das fontes e gera um relatório de inspeção antes de modelar a Silver.

Uso:
    uv run python -m ingestion.inspect_samples psr            # todos os CSVs do PSR (~500 MB)
    uv run python -m ingestion.inspect_samples psr --only 2025 # só o arquivo de 2025 (~14 MB)
    uv run python -m ingestion.inspect_samples mdcr --cd-estado 19 --ano 2023

O relatório vai para docs/profiling/<fonte>.md (sem valores de colunas pessoais).
"""

from __future__ import annotations

import argparse
import logging
import sys
from datetime import UTC, datetime
from pathlib import Path

import duckdb

from ingestion.config import PROFILING_DIR, RAW_DIR
from ingestion.http import local_file_result, make_client
from ingestion.profiling import profile_table, profiles_to_markdown, query_to_markdown
from ingestion.sources import mdcr, psr

log = logging.getLogger("inspect")

# Conversão de número no padrão BR ('1.234,56' / '0,0113' / '-') para DOUBLE, só para a
# inspeção. A versão definitiva será uma macro dbt testada na Silver.
BR_NUM_MACRO = """
CREATE OR REPLACE MACRO br_num(x) AS
    try_cast(replace(replace(nullif(nullif(trim(x), '-'), ''), '.', ''), ',', '.') AS DOUBLE)
"""

PSR_NUMERIC = (
    "NR_AREA_TOTAL", "NR_ANIMAL", "NR_PRODUTIVIDADE_ESTIMADA", "NR_PRODUTIVIDADE_SEGURADA",
    "NivelDeCobertura", "VL_LIMITE_GARANTIA", "VL_PREMIO_LIQUIDO", "PE_TAXA",
    "VL_SUBVENCAO_FEDERAL", "VALOR_INDENIZAÇÃO",
)  # fmt: skip

UF_IBGE = {"PR": "41", "SC": "42", "RS": "43"}


def _psr_checks() -> list[tuple[str, str]]:
    in_scope = "SG_UF_PROPRIEDADE IN ('PR','SC','RS')"
    cultura_alvo = (
        "(NM_CULTURA_GLOBAL ILIKE '%soja%' OR NM_CULTURA_GLOBAL ILIKE '%milho%' "
        "OR NM_CULTURA_GLOBAL ILIKE '%trigo%')"
    )
    numeric_fmt = " UNION ALL ".join(
        f"""SELECT '{c}' AS coluna,
            count(*) FILTER (WHERE "{c}" LIKE '%,%') AS com_virgula,
            count(*) FILTER (WHERE "{c}" LIKE '%.%' AND "{c}" NOT LIKE '%,%') AS so_ponto,
            count(*) FILTER (WHERE "{c}" LIKE '%.%' AND "{c}" LIKE '%,%') AS ponto_e_virgula,
            count(*) FILTER (WHERE br_num("{c}") IS NULL
                             AND trim(coalesce("{c}", '')) NOT IN ('', '-')) AS falha_conversao,
            count(*) FILTER (WHERE br_num("{c}") < 0) AS negativos,
            count(*) FILTER (WHERE br_num("{c}") = 0) AS zeros
        FROM psr"""
        for c in PSR_NUMERIC
    )
    return [
        (
            "1. Volume por arquivo e ANO_APOLICE (há sobreposição entre arquivos?)",
            """SELECT regexp_extract(filename, '([^/\\\\]+)$') AS arquivo,
                      min(ANO_APOLICE) AS ano_min, max(ANO_APOLICE) AS ano_max,
                      count(*) AS linhas
               FROM psr GROUP BY 1 ORDER BY 1""",
        ),
        (
            "2. Linhas por ANO_APOLICE",
            "SELECT ANO_APOLICE, count(*) AS linhas FROM psr GROUP BY 1 ORDER BY 1",
        ),
        (
            "3. Candidatas a chave: ID_PROPOSTA, (seguradora, NR_APOLICE), linha inteira",
            """SELECT count(*) AS linhas,
                      count(DISTINCT ID_PROPOSTA) AS id_proposta_distintos,
                      count(*) FILTER (WHERE ID_PROPOSTA IS NULL OR ID_PROPOSTA IN ('', '-'))
                          AS id_proposta_vazio,
                      count(DISTINCT (NM_RAZAO_SOCIAL, NR_APOLICE)) AS seguradora_apolice_distintos,
                      count(DISTINCT (NM_RAZAO_SOCIAL, NR_APOLICE, NM_CULTURA_GLOBAL, ID_PROPOSTA))
                          AS combinacao_4_distintos
               FROM psr""",
        ),
        (
            "4. ID_PROPOSTA repetido: exemplos (o que difere entre as linhas?)",
            """WITH d AS (SELECT ID_PROPOSTA FROM psr GROUP BY 1 HAVING count(*) > 1 LIMIT 5)
               SELECT p.ID_PROPOSTA, p.NR_APOLICE, p.ANO_APOLICE, p.NM_CULTURA_GLOBAL,
                      p.VL_LIMITE_GARANTIA, p.VALOR_INDENIZAÇÃO, p.EVENTO_PREPONDERANTE,
                      regexp_extract(p.filename, '([^/\\\\]+)$') AS arquivo
               FROM psr p JOIN d USING (ID_PROPOSTA) ORDER BY 1""",
        ),
        (
            "5. Tipo de seguro (NM_CLASSIF_PRODUTO)",
            "SELECT NM_CLASSIF_PRODUTO, count(*) n FROM psr GROUP BY 1 ORDER BY n DESC",
        ),
        (
            "6. Culturas-alvo no Sul: grafias reais de NM_CULTURA_GLOBAL",
            f"""SELECT NM_CULTURA_GLOBAL, count(*) n,
                       sum(br_num(VL_LIMITE_GARANTIA)) AS soma_lg
                FROM psr WHERE {in_scope} AND {cultura_alvo}
                GROUP BY 1 ORDER BY n DESC""",
        ),
        (
            "7. Evento preponderante x indenização (consistência do sinistro)",
            """SELECT EVENTO_PREPONDERANTE,
                      count(*) AS n,
                      count(*) FILTER (WHERE br_num(VALOR_INDENIZAÇÃO) > 0) AS com_indenizacao,
                      round(sum(br_num(VALOR_INDENIZAÇÃO)) / 1e6, 1) AS indenizacao_mi
               FROM psr GROUP BY 1 ORDER BY n DESC""",
        ),
        (
            "8. Indenização sem evento e evento sem indenização",
            """SELECT
                 count(*) FILTER (WHERE br_num(VALOR_INDENIZAÇÃO) > 0
                                  AND trim(coalesce(EVENTO_PREPONDERANTE,'')) IN ('','-'))
                   AS indenizacao_sem_evento,
                 count(*) FILTER (WHERE coalesce(br_num(VALOR_INDENIZAÇÃO),0) = 0
                                  AND trim(coalesce(EVENTO_PREPONDERANTE,'')) NOT IN ('','-'))
                   AS evento_sem_indenizacao
               FROM psr""",
        ),
        (
            "9. Formato dos campos numéricos (vírgula decimal? ponto de milhar? negativos?)",
            numeric_fmt,
        ),
        (
            "10. Sanidade do alvo: indenização > importância segurada",
            """SELECT count(*) FILTER (WHERE br_num(VALOR_INDENIZAÇÃO) > br_num(VL_LIMITE_GARANTIA))
                        AS indeniz_maior_que_lg,
                      count(*) FILTER (WHERE coalesce(br_num(VL_LIMITE_GARANTIA), 0) <= 0)
                        AS lg_zero_ou_nulo,
                      max(br_num(VALOR_INDENIZAÇÃO) / nullif(br_num(VL_LIMITE_GARANTIA), 0))
                        AS max_razao
               FROM psr""",
        ),
        (
            "11. Geocódigo: 7 dígitos e coerente com a UF?",
            f"""SELECT SG_UF_PROPRIEDADE,
                       count(*) AS n,
                       count(*) FILTER (WHERE NOT regexp_full_match(
                           coalesce(CD_GEOCMU, ''), '\\d{{7}}')) AS geocod_invalido,
                       count(*) FILTER (WHERE left(CD_GEOCMU, 2) <> CASE SG_UF_PROPRIEDADE
                           {" ".join(f"WHEN '{u}' THEN '{c}'" for u, c in UF_IBGE.items())} END)
                           AS uf_incoerente,
                       count(DISTINCT CD_GEOCMU) AS municipios
                FROM psr WHERE {in_scope} GROUP BY 1 ORDER BY 1""",
        ),
        (
            "12. Mês de início de vigência por cultura no Sul (base para o ano-safra)",
            f"""SELECT NM_CULTURA_GLOBAL,
                       month(try_strptime(DT_INICIO_VIGENCIA, '%d/%m/%Y')) AS mes_inicio,
                       count(*) AS n
                FROM psr WHERE {in_scope} AND {cultura_alvo}
                GROUP BY 1, 2 HAVING count(*) > 50 ORDER BY 1, 2""",
        ),
        (
            "14. Mojibake (texto UTF-8 lido como Latin-1, ex.: 'Ã§' no lugar de 'ç') por coluna",
            " UNION ALL ".join(
                f"""SELECT '{c}' AS coluna,
                       count(*) FILTER (WHERE regexp_matches(
                           "{c}", 'Ã[\\x80-\\xBF]|Â[\\xA0-\\xBF]')) AS linhas_com_mojibake,
                       count(*) FILTER (WHERE regexp_matches("{c}", '[\\x80-\\x9F]'))
                           AS linhas_com_controle_c1
                    FROM psr"""
                for c in (
                    "NM_RAZAO_SOCIAL",
                    "NM_MUNICIPIO_PROPRIEDADE",
                    "NM_CULTURA_GLOBAL",
                    "NM_CLASSIF_PRODUTO",
                    "EVENTO_PREPONDERANTE",
                    "NM_SEGURADO",
                )
            ),
        ),
        (
            "13. ANO_APOLICE x ano de DT_APOLICE x ano de início de vigência",
            """SELECT
                 count(*) FILTER (WHERE ANO_APOLICE
                     <> strftime(try_strptime(DT_APOLICE, '%d/%m/%Y'), '%Y'))
                   AS ano_apolice_difere_dt_apolice,
                 count(*) FILTER (WHERE try_strptime(DT_INICIO_VIGENCIA,'%d/%m/%Y') IS NULL)
                   AS inicio_vigencia_invalido,
                 count(*) FILTER (WHERE try_strptime(DT_FIM_VIGENCIA,'%d/%m/%Y')
                                      < try_strptime(DT_INICIO_VIGENCIA,'%d/%m/%Y'))
                   AS fim_antes_do_inicio
               FROM psr""",
        ),
    ]


def _n_cols(con: duckdb.DuckDBPyConnection, path: Path) -> int:
    return len(con.execute(f"DESCRIBE SELECT * FROM {psr.read_csv_sql(path)}").fetchall()) - 1


def _write_report(name: str, sections: list[str]) -> Path:
    PROFILING_DIR.mkdir(parents=True, exist_ok=True)
    path = PROFILING_DIR / f"{name}.md"
    path.write_text("\n\n".join(sections) + "\n", encoding="utf-8")
    return path


def inspect_psr(only: str | None, reuse: bool) -> Path:
    with make_client() as client:
        resources = psr.list_resources(client)
        csvs = psr.csv_resources(resources)
        if only:
            csvs = [r for r in csvs if only in psr.period_from_name(r.name)]
        if not csvs:
            raise SystemExit(f"Nenhum CSV do PSR corresponde a --only={only!r}")
        downloads = []
        for r in csvs:
            local = RAW_DIR / "psr" / r.slug
            if reuse and local.exists():
                log.info("Reusando %s", local)
                downloads.append((r, local_file_result(local)))
            else:
                log.info("Baixando %s (%s)", r.name, r.url)
                downloads.append((r, psr.download_resource(client, r, RAW_DIR)))

    utf8_paths = []
    for _, d in downloads:
        log.info("Transcodificando %s para UTF-8", d.path.name)
        utf8_paths.append(
            psr.transcode_latin1_to_utf8(d.path, d.path.parent / "_utf8" / d.path.name)
        )

    con = psr.connect()
    con.execute(BR_NUM_MACRO)
    union = " UNION ALL BY NAME ".join(f"SELECT * FROM {psr.read_csv_sql(p)}" for p in utf8_paths)
    con.execute(f"CREATE TABLE psr AS {union}")

    header = [
        f"# Inspeção PSR / SISSER — {datetime.now(UTC):%Y-%m-%d %H:%M} UTC",
        "Arquivos baixados:\n\n"
        + "\n".join(
            f"- `{r.slug}` — {d.size_bytes / 1e6:.1f} MB, sha256 `{d.sha256[:16]}…`, "
            f"Last-Modified: {d.last_modified}, CKAN last_modified: {r.last_modified}"
            for r, d in downloads
        ),
        "Colunas por arquivo (sem a coluna técnica filename): "
        + ", ".join(
            f"`{r.slug}`={_n_cols(con, p)}" for (r, _), p in zip(downloads, utf8_paths, strict=True)
        ),
        "## Perfil de colunas (tudo lido como VARCHAR)",
        profiles_to_markdown(profile_table(con, "psr", hide_values=psr.SENSITIVE_COLUMNS)),
    ]
    checks = [f"## {title}\n\n{query_to_markdown(con, sql)}" for title, sql in _psr_checks()]
    return _write_report("psr", header + checks)


def inspect_mdcr(cd_estado: str, ano: str) -> Path:
    odata_filter = mdcr.odata_filter_eq(cdEstado=cd_estado, AnoEmissao=ano)
    with make_client() as client:
        df = mdcr.fetch_partition(
            client, mdcr.ENTITY_CUSTEIO_MUNICIPIO, odata_filter=odata_filter
        ).df
    if df.empty:
        raise SystemExit("MDCR: nenhuma linha retornada")
    raw_path = RAW_DIR / "mdcr" / f"custeio_municipio_produto_uf{cd_estado}_{ano}.csv"
    raw_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(raw_path, index=False)

    con = duckdb.connect()
    con.execute(BR_NUM_MACRO)
    con.register("df", df)
    con.execute("CREATE TABLE mdcr AS SELECT * FROM df")
    key = [c for c in mdcr.CUSTEIO_MUNICIPIO_COLUMNS if c not in ("VlCusteio", "AreaCusteio")]
    key_sql = ", ".join(f'"{c}"' for c in key)
    checks = [
        ("Período coberto", "SELECT AnoEmissao, count(*) n FROM mdcr GROUP BY 1 ORDER BY 1"),
        (
            "Grão: as 14 dimensões identificam a linha?",
            f"SELECT count(*) AS linhas, count(DISTINCT ({key_sql})) AS chaves_distintas FROM mdcr",
        ),
        (
            "Produtos (nomeProduto x cdProduto), top 30 por valor",
            """SELECT nomeProduto, cdProduto, Atividade, count(*) n,
                      round(sum(br_num(VlCusteio)) / 1e6, 2) AS vl_mi
               FROM mdcr GROUP BY ALL ORDER BY vl_mi DESC LIMIT 30""",
        ),
        (
            "Soja / milho / trigo: grafias e códigos",
            """SELECT nomeProduto, cdProduto, count(*) n FROM mdcr
               WHERE nomeProduto ILIKE '%soja%' OR nomeProduto ILIKE '%milho%'
                  OR nomeProduto ILIKE '%trigo%' GROUP BY ALL ORDER BY n DESC""",
        ),
        (
            "Soja / milho / trigo: mês de emissão (define o ano-safra do crédito)",
            """SELECT MesEmissao,
                      round(sum(br_num(VlCusteio))
                            FILTER (WHERE nomeProduto ILIKE '%soja%') / 1e6, 1) AS soja_mi,
                      round(sum(br_num(VlCusteio))
                            FILTER (WHERE nomeProduto ILIKE '%milho%') / 1e6, 1) AS milho_mi,
                      round(sum(br_num(VlCusteio))
                            FILTER (WHERE nomeProduto ILIKE '%trigo%') / 1e6, 1) AS trigo_mi
               FROM mdcr GROUP BY 1 ORDER BY 1""",
        ),
        (
            "Soja / milho / trigo: cdTipoSeguro (proxy de mitigação por seguro/Proagro?)",
            """SELECT cdTipoSeguro, count(*) n, round(sum(br_num(VlCusteio)) / 1e6, 1) vl_mi
               FROM mdcr WHERE nomeProduto ILIKE '%soja%' OR nomeProduto ILIKE '%milho%'
                  OR nomeProduto ILIKE '%trigo%' GROUP BY 1 ORDER BY vl_mi DESC""",
        ),
        (
            "Códigos sem descrição na API (precisam de tabela de domínio)",
            """SELECT 'cdTipoSeguro' campo, cdTipoSeguro valor, count(*) n FROM mdcr GROUP BY ALL
               UNION ALL SELECT 'cdModalidade', cdModalidade, count(*) FROM mdcr GROUP BY ALL
               UNION ALL SELECT 'Atividade', Atividade, count(*) FROM mdcr GROUP BY ALL
               UNION ALL SELECT 'cdPrograma', cdPrograma, count(*) FROM mdcr GROUP BY ALL
               ORDER BY campo, n DESC""",
        ),
        (
            "codIbge (7 dígitos?) x cdEstado",
            """SELECT cdEstado, left(codIbge, 2) uf_ibge, count(*) n,
                      count(*) FILTER (WHERE NOT regexp_full_match(codIbge, '\\d{7}')) invalidos
               FROM mdcr GROUP BY ALL ORDER BY n DESC""",
        ),
        (
            "Valores e área: zeros, negativos, formato",
            """SELECT count(*) FILTER (WHERE br_num(VlCusteio) <= 0) vl_zero_ou_neg,
                      count(*) FILTER (WHERE br_num(AreaCusteio) = 0) area_zero,
                      count(*) FILTER (WHERE br_num(VlCusteio) IS NULL) vl_falha_conversao,
                      count(*) FILTER (WHERE VlCusteio LIKE '%,%') vl_com_virgula
               FROM mdcr""",
        ),
    ]
    sections = [
        f"# Inspeção MDCR / {mdcr.ENTITY_CUSTEIO_MUNICIPIO} — {datetime.now(UTC):%Y-%m-%d %H:%M}",
        f"Partição completa: {len(df)} linhas, filtro OData: `{odata_filter}` "
        f"(sem $skip; menor que o $top de {mdcr.DEFAULT_TOP}, logo não truncada).",
        "## Perfil de colunas",
        profiles_to_markdown(profile_table(con, "mdcr", exclude=frozenset())),
    ] + [f"## {t}\n\n{query_to_markdown(con, s)}" for t, s in checks]
    return _write_report("mdcr", sections)


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="fonte", required=True)
    p_psr = sub.add_parser("psr")
    p_psr.add_argument("--only", help="Trecho do período, ex.: 2025 ou 2016_2024")
    p_psr.add_argument("--reuse", action="store_true", help="Reusa CSVs já baixados em data/raw")
    p_mdcr = sub.add_parser("mdcr")
    p_mdcr.add_argument("--cd-estado", default="19", help="Código BCB da UF (19 = PR)")
    p_mdcr.add_argument("--ano", default="2023", help="AnoEmissao")
    args = parser.parse_args(argv)

    if args.fonte == "psr":
        path = inspect_psr(args.only, args.reuse)
    else:
        path = inspect_mdcr(args.cd_estado, args.ano)
    print(f"Relatório: {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
