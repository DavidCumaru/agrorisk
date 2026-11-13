# Imagem do Airflow estendida com as dependências do AgroRisk.
# Versão fixa (não "latest"): 3.3.2 é a última patch da 3.3; a 3.4.0 saiu em 2026-11-06.
ARG AIRFLOW_VERSION=3.3.2
ARG PYTHON_VERSION=3.12
FROM apache/airflow:${AIRFLOW_VERSION}-python${PYTHON_VERSION}

ARG AIRFLOW_VERSION=3.3.2
ARG PYTHON_VERSION=3.12

# 0) Biblioteca de sistema do OpenMP, exigida pelo LightGBM no scoring (sem ela:
#    "libgomp.so.1: cannot open shared object file"; descoberto no teste da DAG score_risco).
USER root
RUN apt-get update \
 && apt-get install -y --no-install-recommends libgomp1 \
 && rm -rf /var/lib/apt/lists/*

USER airflow

# 1) dbt num venv separado: dbt e Airflow têm árvores de dependência grandes e que mudam em
#    ritmos diferentes. Isolar evita que um upgrade de um quebre o outro.
#    pandas e scipy: usados pelo modelo Python do dbt que calcula o SPI.
RUN python -m venv /opt/airflow/dbt-venv \
 && /opt/airflow/dbt-venv/bin/pip install --no-cache-dir \
      "dbt-core>=1.12,<1.13" "dbt-duckdb>=1.11,<1.12" "duckdb>=1.5.5,<1.6" \
      "pandas>=2.2" "scipy>=1.13"

# 2) Dependências da ingestão no ambiente do Airflow, respeitando os constraints oficiais
#    (prática recomendada pela Apache para não "desalinhar" o Airflow).
COPY docker/airflow/requirements-ingestion.txt /tmp/requirements-ingestion.txt
RUN pip install --no-cache-dir \
      "apache-airflow==${AIRFLOW_VERSION}" \
      -r /tmp/requirements-ingestion.txt \
      --constraint "https://raw.githubusercontent.com/apache/airflow/constraints-${AIRFLOW_VERSION}/constraints-${PYTHON_VERSION}.txt"

# 3) Scoring (Fase 5) num terceiro venv, com as MESMAS versões do treino (geradas do uv.lock):
#    o modelo é serializado e versões diferentes de scikit-learn/LightGBM quebram o pickle.
COPY docker/airflow/requirements-ml.txt /tmp/requirements-ml.txt
RUN python -m venv /opt/airflow/ml-venv \
 && /opt/airflow/ml-venv/bin/pip install --no-cache-dir -r /tmp/requirements-ml.txt

ENV DBT_BIN=/opt/airflow/dbt-venv/bin/dbt
ENV ML_PYTHON=/opt/airflow/ml-venv/bin/python
