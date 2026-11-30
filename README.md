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

> 🚧 **Status: Fase 6 (API, dashboard e monitoramento) concluída; próxima: Fase 7
> (documentação e storytelling).**

**Resultado principal (safra 2025/26, R$ 27,0 bi de custeio no PR, SC e RS):** a perda
climática esperada é de R$ 643 mi (2,4% da exposição) num ano climatologicamente normal,
R$ 1,06 bi (3,9%) em La Niña e R$ 1,43 bi (5,3%) no ano ruim de 1 em 20. Os 10% de
municípios mais expostos concentram 42% da perda esperada, e a diversificação geográfica
reduz o P95 em só 16%: o risco é sistêmico. Esses valores **subestimam** os extremos (o
modelo previu 64% da perda da seca de 2021/22). Método: [`docs/adr/0011`](docs/adr/0011-cenarios-por-reamostragem-do-clima.md);
análise: [`03_cenarios_credito`](notebooks/03_cenarios_credito.ipynb).

---

## Como funciona (visão técnica)

```
Fontes públicas ──► Bronze (Parquet + metadados) ──► Silver (dbt) ──► Gold (star schema)
 PSR, MDCR, clima,     DAG do Airflow por fonte        tipagem, limpeza,   fatos, dimensões
 ENSO, IBGE, ZARC      idempotente, com backfill       ano-safra, IPCA     e marts p/ ML e BI
                                                                              │
                                    modelos (baseline → GLM Tweedie → LightGBM)
                                    cenários ENSO → perda esperada (fct_score_risco)
                                                                              │
                          monitoramento ──► snapshot versionado (data/serving) ──► API + dashboard
```

| Camada | Ferramenta | Onde |
|---|---|---|
| Orquestração | Apache Airflow 3.3 (Docker, LocalExecutor) | `airflow/dags/` |
| Ingestão | Python 3.12, httpx, DuckDB | `ingestion/` |
| Transformação | dbt-core 1.12 + dbt-duckdb (perfil alternativo Snowflake) | `dbt/` |
| Warehouse local | DuckDB | `data/warehouse/` (não versionado) |
| Modelagem | LightGBM, scikit-learn, MLflow (registro, alias champion) | `ml/` |
| Serving | snapshot Parquet versionado, troca atômica | `servico/` |
| API | FastAPI | `api/` |
| Dashboard | Streamlit + Plotly | `app/` |
| Qualidade | testes dbt, pytest, ruff, GitHub Actions | `dbt/tests/`, `tests/`, `.github/` |

**Camada Gold (star schema):** fatos `fct_apolice_psr`, `fct_credito_custeio`,
`fct_clima_municipio_safra`; dimensões `dim_municipio`, `dim_cultura`, `dim_safra`,
`dim_cenario`; marts `mart_features_risco` (ML) e `mart_exposicao_risco` (BI, com contrato
de tipos). **Score:** `fct_score_simulacao` (cada ano climático simulado), `fct_score_risco`
(município × cultura × cenário) e os marts `mart_risco_agregado` e `mart_risco_cenarios`.

- Lineage: [`docs/lineage.md`](docs/lineage.md) (diagrama gerado do dbt). A versão navegável é
  o artefato `dbt-docs` de cada execução do CI, ou `cd dbt && uv run dbt docs serve`.
- Dicionário de dados da Gold: [`docs/dicionario_gold.md`](docs/dicionario_gold.md).
- Decisões de arquitetura: [`docs/adr/`](docs/adr/). Fontes e peculiaridades:
  [`docs/fontes.md`](docs/fontes.md). Relatórios de inspeção: [`docs/profiling/`](docs/profiling/).

## Rodando localmente

Pré-requisitos: [uv](https://docs.astral.sh/uv/) e, para o Airflow, Docker Desktop (WSL2 no
Windows). O uv instala o Python 3.12 sozinho.

```bash
uv sync                                   # cria .venv com tudo (ingestão, dbt, ML, produto, dev)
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
[`02_clima_safra`](notebooks/02_clima_safra.ipynb) (clima × perda). Cenários sobre a
carteira: [`03_cenarios_credito`](notebooks/03_cenarios_credito.ipynb).

Inspecionar as fontes antes de modelar:

```bash
uv run python -m ingestion.inspect_samples psr                   # baixa ~500 MB do MAPA
uv run python -m ingestion.inspect_samples psr --reuse           # reusa o que já baixou
uv run python -m ingestion.inspect_samples mdcr --cd-estado 19 --ano 2023   # PR, 2023
```

Modelagem (MLflow local em `mlflow.db`; UI: `uv run mlflow ui --backend-store-uri sqlite:///mlflow.db`):

```bash
uv run python -m ml.avaliar   # validação temporal e espacial -> docs/ml/comparacao_modelos.md
uv run python -m ml.final     # treina os campeões, registra no MLflow (alias champion), SHAP
```

Cenários sobre a carteira (o scoring lê o bundle exportado do `champion` em `data/ml/modelos/`):

```bash
uv run python -m ml.score --safra-referencia 2025     # 1.191 mun. × 4 ciclos × 34 anos climáticos
cd dbt && uv run dbt build --profiles-dir . --select tag:score assert_score_reconcilia_credito   --vars '{safra_referencia: 2025, fracao_mitigada_seguro: 0.0}'
```

Produto (API, dashboard e monitoramento sobre o snapshot publicado):

```bash
uv run python -m ml.monitoramento            # frescor, deriva (PSI), domínio, estabilidade, backtest
uv run python -m servico.snapshot            # valida e publica data/serving/v=<id> (ponteiro ATUAL)
uv run uvicorn api.main:app --reload         # API: http://localhost:8000/docs
uv run streamlit run app/dashboard.py        # dashboard: http://localhost:8501
# ou em containers (imagem própria, snapshot somente leitura):
docker compose --profile produto up -d --build api dashboard
```

Exemplo: `curl -X POST localhost:8000/operacoes/avaliar -H "Content-Type: application/json"
-d '{"cd_municipio_ibge":"4104808","cultura":"soja","valor_credito":1000000}'` devolve a
perda esperada da operação em cada cenário, a faixa de risco e o snapshot usado. Decisões:
[`docs/adr/0012`](docs/adr/0012-serving-por-snapshot-e-monitoramento.md).

Airflow:

```bash
cp .env.example .env                      # ajuste o segredo JWT
docker compose up -d --build              # UI em http://localhost:8080 (airflow/airflow)
docker compose exec airflow-scheduler airflow dags test agrorisk_smoke
# DAGs: bronze_psr (semanal), bronze_mdcr (mensal; backfill: conf {"anos": [2013, ...]}),
#       bronze_clima (POWER), bronze_zarc, bronze_estrutura (PAM, bioma),
#       bronze_referencias (IPCA, ONI, IBGE),
#       transform_dbt (disparada por qualquer Asset do Bronze),
#       score_risco (disparada pela Gold: scoring -> dbt -> monitoramento -> snapshot;
#                    outra safra: conf {"safra_referencia": 2026})
docker compose down
```

## Limitações conhecidas (serão detalhadas no model card)

- O PSR cobre apenas apólices **subvencionadas** (viés de seleção).
- O crédito (MDCR) é **agregado** por município × produto × mês; não é inadimplência por contrato.
- A taxa de perda do seguro é um **proxy de choque de renda** do produtor, não uma PD.
- Safras recentes têm sinistros ainda não pagos: só entram no treino células com colheita
  encerrada há 12 meses ou mais do corte do PSR.
- O clima vem de uma grade de ~55 km: os 1.191 municípios têm 182 séries distintas, e a
  geada local quase não aparece (ver `docs/adr/0007`).
- O PSR não identifica cancelamentos; as contagens anuais ficam ~4% abaixo dos números divulgados pelo MAPA (ver `docs/fontes.md`).
