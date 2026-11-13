# AgroRisk — risco climático na carteira de crédito rural

> **Pergunta de negócio:** dado o clima de uma safra, quanto da exposição de crédito rural de
> custeio em cada município e cultura está em risco de perda? E como esse risco muda em
> cenários de La Niña, El Niño e estresse severo?

**Para quem:** diretoria de riscos (CRO), diretoria de crédito e analistas de crédito rural de
uma cooperativa no Sul do Brasil.

**Decisões que apoia:** limites de exposição por município × cultura · exigência ou incentivo
de seguro rural · precificação ajustada ao risco climático · monitoramento pré-safra e durante
a safra.

**Escopo do MVP:** PR, SC e RS · soja, milho e trigo · seguro desde 2006/07, crédito desde 2013 ·
unidade de análise: município (IBGE) × cultura × ano-safra.

> 🚧 **Status: Fase 3 (Gold: star schema, marts, lineage) concluída; próxima: Fase 4 (modelagem).**
> O resultado principal e o mapa entram aqui quando existirem; nada é antecipado.

---

## Como funciona (visão técnica)

```
Fontes públicas ──► Bronze (Parquet + metadados) ──► Silver (dbt) ──► Gold (star schema)
 PSR, MDCR, clima,     DAG do Airflow por fonte        tipagem, limpeza,   fatos, dimensões
 ENSO, IBGE, ZARC      idempotente, com backfill       ano-safra, IPCA     e marts p/ ML e BI
                                                                              │
                                    modelos (baseline → GLM Tweedie → LightGBM)
                                    cenários ENSO → perda esperada → API + dashboard
```

| Camada | Ferramenta | Onde |
|---|---|---|
| Orquestração | Apache Airflow 3.3 (Docker, LocalExecutor) | `airflow/dags/` |
| Ingestão | Python 3.12, httpx, DuckDB | `ingestion/` |
| Transformação | dbt-core 1.12 + dbt-duckdb (perfil alternativo Snowflake) | `dbt/` |
| Warehouse local | DuckDB | `data/warehouse/` (não versionado) |
| Qualidade | testes dbt, pytest, ruff, GitHub Actions | `dbt/tests/`, `tests/`, `.github/` |

**Camada Gold (star schema):** fatos `fct_apolice_psr`, `fct_credito_custeio`,
`fct_clima_municipio_safra`; dimensões `dim_municipio`, `dim_cultura`, `dim_safra`,
`dim_cenario`; marts `mart_features_risco` (ML) e `mart_exposicao_risco` (BI, com contrato
de tipos).

- Lineage: [`docs/lineage.md`](docs/lineage.md) (diagrama gerado do dbt). A versão navegável é
  o artefato `dbt-docs` de cada execução do CI, ou `cd dbt && uv run dbt docs serve`.
- Dicionário de dados da Gold: [`docs/dicionario_gold.md`](docs/dicionario_gold.md).
- Decisões de arquitetura: [`docs/adr/`](docs/adr/). Fontes e peculiaridades:
  [`docs/fontes.md`](docs/fontes.md). Relatórios de inspeção: [`docs/profiling/`](docs/profiling/).

## Rodando localmente

Pré-requisitos: [uv](https://docs.astral.sh/uv/) e, para o Airflow, Docker Desktop (WSL2 no
Windows). O uv instala o Python 3.12 sozinho.

```bash
uv sync                                   # cria .venv com tudo (ingestão, dbt, dev)
uv run pytest                             # testes unitários (sem rede)
uv run pytest -m network                  # testes de contrato contra as APIs reais

cd dbt && uv run dbt build --profiles-dir .   # transforma (DuckDB local)
```

Carga Bronze (o mesmo código que as DAGs executam) e transformação:

```bash
uv run python -m ingestion.run psr          # só baixa se o recurso mudou no CKAN
uv run python -m ingestion.run mdcr         # 42 partições UF × ano (2013 → hoje), ~1 h
uv run python -m ingestion.run ipca
uv run python -m ingestion.run ibge
uv run python -m ingestion.run ibge_malha   # pontos de consulta do clima
uv run python -m ingestion.run clima        # NASA POWER, 1.191 municípios, ~15 min
uv run python -m ingestion.run oni
uv run python -m ingestion.run zarc         # tábua de risco da safra de referência
uv run python -m ingestion.run pam          # produção agrícola municipal (SIDRA), ~3 min
uv run python -m ingestion.run bioma
cd dbt && uv run dbt build --profiles-dir .   # Silver + Gold + testes + reconciliações
uv run dbt docs generate --profiles-dir . && cd .. && uv run python scripts/gerar_docs_gold.py
```

EDA: [`01_eda_psr_mdcr`](notebooks/01_eda_psr_mdcr.ipynb) (perda e exposição) e
[`02_clima_safra`](notebooks/02_clima_safra.ipynb) (clima × perda).

Inspecionar as fontes antes de modelar:

```bash
uv run python -m ingestion.inspect_samples psr                   # baixa ~500 MB do MAPA
uv run python -m ingestion.inspect_samples psr --reuse           # reusa o que já baixou
uv run python -m ingestion.inspect_samples mdcr --cd-estado 19 --ano 2023   # PR, 2023
```

Airflow:

```bash
cp .env.example .env                      # ajuste o segredo JWT
docker compose up -d --build              # UI em http://localhost:8080 (airflow/airflow)
docker compose exec airflow-scheduler airflow dags test agrorisk_smoke
# DAGs: bronze_psr (semanal), bronze_mdcr (mensal; backfill: conf {"anos": [2013, ...]}),
#       bronze_clima (POWER), bronze_zarc, bronze_estrutura (PAM, bioma),
#       bronze_referencias (IPCA, ONI, IBGE),
#       transform_dbt (disparada por qualquer Asset do Bronze)
docker compose down
```

## Limitações conhecidas (serão detalhadas no model card)

- O PSR cobre apenas apólices **subvencionadas** (viés de seleção).
- O crédito (MDCR) é **agregado** por município × produto × mês; não é inadimplência por contrato.
- A taxa de perda do seguro é um **proxy de choque de renda** do produtor, não uma PD.
- O clima vem de uma grade de ~55 km: os 1.191 municípios têm 182 séries distintas, e a
  geada local quase não aparece (ver `docs/adr/0007`).
- O PSR não identifica cancelamentos; as contagens anuais ficam ~4% abaixo dos números divulgados pelo MAPA (ver `docs/fontes.md`).
