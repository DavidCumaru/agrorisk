"""Escrita da camada Bronze: Parquet por partição, atômico, com metadados de ingestão.

Contrato de toda partição Bronze (ver docs/adr/0002):
- campos de negócio como VARCHAR, como vieram da fonte (exceto minimização de PII);
- colunas técnicas: _source, _source_url, _extracted_at, _file_sha256 (+ extras por fonte);
- reprocessar a partição a substitui por inteiro (idempotência);
- um _manifest.json por fonte registra o que foi gravado (linhas, hash, chave de mudança).
"""

from __future__ import annotations

import json
import logging
import os
import time
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path

import duckdb

log = logging.getLogger(__name__)


@dataclass
class PartitionResult:
    source: str
    partition: str
    path: str
    rows: int
    skipped: bool = False
    extra: dict[str, str | int | None] = field(default_factory=dict)


def utc_now_iso() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat()


def _sql_literal(value: str | int | None) -> str:
    if value is None:
        return "NULL::VARCHAR"
    return "'" + str(value).replace("'", "''") + "'"


def write_partition(
    con: duckdb.DuckDBPyConnection,
    select_sql: str,
    dest: Path,
    metadata: dict[str, str | int | None],
) -> int:
    """Grava `select_sql` + colunas de metadados em `dest` (Parquet zstd), de forma atômica.

    Escreve num arquivo temporário e renomeia: um leitor (dbt) nunca vê Parquet pela metade.
    Retorna o número de linhas gravadas.
    """
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(".parquet.tmp")
    meta_cols = ", ".join(f"{_sql_literal(v)} AS {k}" for k, v in metadata.items())
    tmp_sql = str(tmp).replace("\\", "/").replace("'", "''")
    con.execute(
        f"COPY (SELECT *, {meta_cols} FROM ({select_sql})) "
        f"TO '{tmp_sql}' (FORMAT parquet, COMPRESSION zstd)"
    )
    rows = con.execute(f"SELECT count(*) FROM read_parquet('{tmp_sql}')").fetchone()[0]
    os.replace(tmp, dest)
    return int(rows)


class Manifest:
    """Registro JSON do que existe numa fonte Bronze (base para detecção de mudança)."""

    def __init__(self, source_dir: Path) -> None:
        self.path = source_dir / "_manifest.json"
        self.data: dict[str, dict] = (
            json.loads(self.path.read_text(encoding="utf-8")) if self.path.exists() else {}
        )

    def get(self, partition: str) -> dict | None:
        return self.data.get(partition)

    def record(self, result: PartitionResult) -> None:
        self.data[result.partition] = {**asdict(result), "recorded_at": utc_now_iso()}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(self.data, indent=2, ensure_ascii=False), encoding="utf-8")
        # No Windows, antivírus/indexador às vezes seguram o arquivo por alguns ms e o rename
        # falha com "Acesso negado" (aconteceu na carga do clima). Tenta de novo antes de falhar.
        for tentativa in range(5):
            try:
                os.replace(tmp, self.path)
                return
            except PermissionError:
                if tentativa == 4:
                    raise
                time.sleep(0.2 * (tentativa + 1))
