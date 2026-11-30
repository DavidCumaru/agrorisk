# Imagem do produto: API (FastAPI) e dashboard (Streamlit) sobre o snapshot de serving.
# Separada da imagem do Airflow: sem dbt, sem LightGBM/MLflow; só leitura de Parquet.
FROM python:3.12-slim

# uv na mesma versão usada no desenvolvimento; instala exatamente o que está no uv.lock.
COPY --from=ghcr.io/astral-sh/uv:0.13.8 /uv /bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PROJECT_ENVIRONMENT=/opt/venv

WORKDIR /app
COPY pyproject.toml uv.lock ./
# Dependências principais + grupo "produto"; sem os grupos de dev, dbt e ML.
RUN uv sync --locked --no-default-groups --group produto --no-install-project

COPY servico ./servico
COPY api ./api
COPY app ./app

ENV PATH=/opt/venv/bin:$PATH \
    PYTHONPATH=/app \
    AGRORISK_SERVING_DIR=/dados/serving
# Usuário sem privilégios: o snapshot é montado somente leitura.
RUN useradd --create-home --uid 1000 agrorisk
USER agrorisk
EXPOSE 8000 8501
CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000"]
