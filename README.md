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

> 🚧 **Status: Fase 1 (PSR + MDCR, Bronze e Silver) concluída; próxima: Fase 2 (clima e ENSO).**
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

Decisões de arquitetura: [`docs/adr/`](docs/adr/). Fontes e peculiaridades conhecidas:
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
cd dbt && uv run dbt build --profiles-dir .   # Silver + testes + reconciliações
```

EDA da Fase 1: [`notebooks/01_eda_psr_mdcr.ipynb`](notebooks/01_eda_psr_mdcr.ipynb).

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
#       bronze_referencias (IPCA + IBGE), transform_dbt (disparada pelos Assets do Bronze)
docker compose down
```

## Limitações conhecidas (serão detalhadas no model card)

- O PSR cobre apenas apólices **subvencionadas** (viés de seleção).
- O crédito (MDCR) é **agregado** por município × produto × mês; não é inadimplência por contrato.
- A taxa de perda do seguro é um **proxy de choque de renda** do produtor, não uma PD.
- O PSR não identifica cancelamentos; as contagens anuais ficam ~4% abaixo dos números divulgados pelo MAPA (ver `docs/fontes.md`).
