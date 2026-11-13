# ADR 0003 — Ambiente: uv + Python 3.12 no host, Airflow 3.3 em Docker

**Status:** aceito (2026-11-13)

## Contexto
Windows 11, 16 GB de RAM, Docker Desktop com WSL2 e nenhuma distro Linux instalada. O Airflow
não roda nativamente no Windows.

## Decisão
- **uv** gerencia Python e dependências, com lockfile (`uv.lock`) usado pelo CI
  (`uv sync --locked`).
- **Python 3.12**: suportado por Airflow 3.3, dbt 1.12, LightGBM e scikit-learn; 3.13 e 3.14
  ainda têm suporte irregular em libs científicas.
- **Airflow 3.3.2** (não a 3.4.0, lançada há uma semana) em Docker com **LocalExecutor**:
  sem Redis nem worker Celery, o que economiza cerca de 1–2 GB de RAM.
- **dbt num venv separado dentro da imagem**, para não conflitar com as dependências do Airflow.
  A ingestão é instalada no ambiente do Airflow com os constraints oficiais.
- **duckdb 1.5.x** (não 2.0.0): o próprio `dbt-duckdb` ainda fixa 1.5.5 no extra `md`.

## Consequências
- O desenvolvimento diário (ingestão, dbt, notebooks) roda no host, rápido. O Airflow sobe
  só para orquestrar.
- Bind mount do Windows no container é mais lento para I/O pesado. Se o dbt ficar lento
  dentro do container, mover `data/` para um volume nomeado.
