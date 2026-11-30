"""Caminhos e parâmetros do serving, sobrescrevíveis por env var.

Sem importar ingestion/ml de propósito: a imagem da API e do dashboard não carrega as
dependências de ingestão nem de ML.
"""

from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = Path(os.getenv("AGRORISK_DATA_DIR", ROOT / "data"))
DB_PATH = Path(os.getenv("AGRORISK_DUCKDB_PATH", DATA_DIR / "warehouse" / "agrorisk.duckdb"))
SERVING_DIR = Path(os.getenv("AGRORISK_SERVING_DIR", DATA_DIR / "serving"))
MALHAS_DIR = DATA_DIR / "raw" / "ibge"
MONITORAMENTO_DIR = DATA_DIR / "monitoramento"

PONTEIRO = "ATUAL"  # arquivo com o id do snapshot servido
PREFIXO_VERSAO = "v="
VERSOES_MANTIDAS = 3  # as anteriores ficam para rollback e para o monitoramento comparar

CENARIOS = ("base", "la_nina", "el_nino", "estresse_p95")
CULTURAS = ("soja", "milho", "trigo")
NIVEIS = ("PR", "SC", "RS", "SUL")

# Faixas de risco de uma operação: percentis da taxa esperada no cenário base entre os
# municípios com crédito da mesma cultura. Parâmetro de negócio (a calibrar com o comitê de
# crédito), não estimativa estatística.
PERCENTIS_FAIXA = (0.50, 0.80, 0.95)
NOMES_FAIXA = ("baixa", "moderada", "alta", "muito_alta")
