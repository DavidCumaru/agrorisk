"""Configuração compartilhada: caminhos, escopo e rede, todos sobrescrevíveis por env var."""

from __future__ import annotations

import os
from datetime import date
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _load_dotenv(path: Path) -> None:
    """Carrega KEY=VALUE de um .env sem sobrescrever variáveis já definidas.

    Mínimo de propósito (sem dependência extra): no Docker o compose já injeta o .env.
    """
    if not path.exists():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip())


_load_dotenv(PROJECT_ROOT / ".env")

DATA_DIR = Path(os.getenv("AGRORISK_DATA_DIR", PROJECT_ROOT / "data"))
RAW_DIR = DATA_DIR / "raw"  # arquivos exatamente como baixados (CSV, PDF...)
BRONZE_DIR = Path(os.getenv("AGRORISK_BRONZE_DIR", DATA_DIR / "bronze"))  # Parquet + metadados
PROFILING_DIR = PROJECT_ROOT / "docs" / "profiling"

# Escopo do MVP.
UFS_ESCOPO: tuple[str, ...] = tuple(os.getenv("AGRORISK_UFS", "PR,SC,RS").split(","))
UF_CODIGO_IBGE = {"PR": "41", "SC": "42", "RS": "43"}
MDCR_PRIMEIRO_ANO = 2013
MDCR_ULTIMO_ANO = date.today().year
# Clima desde 1991: a climatologia de referência é 1991-2020 (normal climatológica da OMM).
CLIMA_INICIO = "19910101"
# Tábua do ZARC usada como calendário de referência (janelas são climatológicas; ADR 0008).
ZARC_SAFRA_REFERENCIA = os.getenv("AGRORISK_ZARC_SAFRA", "2025/2026")

# Assets do Airflow (nome -> URI). As DAGs Bronze publicam; a DAG de transformação consome.
ASSETS = {
    "bronze_psr": "file:///opt/agrorisk/data/bronze/psr",
    "bronze_mdcr": "file:///opt/agrorisk/data/bronze/mdcr",
    "bronze_ipca": "file:///opt/agrorisk/data/bronze/ipca",
    "bronze_ibge": "file:///opt/agrorisk/data/bronze/ibge",
    "bronze_clima": "file:///opt/agrorisk/data/bronze/clima",
    "bronze_enso": "file:///opt/agrorisk/data/bronze/enso",
    "bronze_zarc": "file:///opt/agrorisk/data/bronze/zarc",
    "bronze_pam": "file:///opt/agrorisk/data/bronze/pam",
}
# Assets da Gold: transform_dbt publica; o scoring consome e publica o resultado.
ASSETS_GOLD = {
    "gold_features": "file:///opt/agrorisk/data/warehouse/gold/mart_features_risco",
    "gold_score": "file:///opt/agrorisk/data/warehouse/gold/fct_score_risco",
    "serving_snapshot": "file:///opt/agrorisk/data/serving",
}

# dados.agricultura.gov.br tem um WAF que responde com página HTML ao User-Agent padrão
# de clientes HTTP; um UA genérico de navegador resolve. Não identificar o usuário aqui.
USER_AGENT = os.getenv("AGRORISK_USER_AGENT", "Mozilla/5.0 (compatible; agrorisk-portfolio/0.1)")
HTTP_TIMEOUT_S = float(os.getenv("AGRORISK_HTTP_TIMEOUT_S", "300"))


def pii_salt() -> str:
    """Sal para pseudonimizar documentos. Obrigatório: sem ele o hash seria reversível
    por força bruta (o CPF mascarado tem poucos dígitos livres)."""
    salt = os.getenv("AGRORISK_PII_SALT", "")
    if len(salt) < 16:
        raise RuntimeError(
            "Defina AGRORISK_PII_SALT (>= 16 caracteres) no .env. "
            'Gere com: uv run python -c "import secrets; print(secrets.token_urlsafe(32))"'
        )
    return salt
