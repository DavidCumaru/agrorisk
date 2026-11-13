from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import duckdb
import pandas as pd
import pytest

from ingestion import alerting, config, pipelines
from ingestion.bronze import Manifest, PartitionResult, write_partition
from ingestion.sources import ibge
from tests.test_psr import HEADER, _row


def test_write_partition_is_atomic_and_adds_metadata(tmp_path: Path) -> None:
    con = duckdb.connect()
    dest = tmp_path / "fonte" / "p=1" / "part.parquet"
    rows = write_partition(con, "SELECT 'a' AS x UNION ALL SELECT 'b'", dest, {"_source": "t"})
    assert rows == 2
    assert not dest.with_suffix(".parquet.tmp").exists()
    got = duckdb.sql(f"SELECT x, _source FROM '{dest.as_posix()}' ORDER BY x").fetchall()
    assert got == [("a", "t"), ("b", "t")]


def test_write_partition_overwrites_same_partition(tmp_path: Path) -> None:
    con = duckdb.connect()
    dest = tmp_path / "part.parquet"
    write_partition(con, "SELECT 1 AS x", dest, {"_source": "t"})
    write_partition(con, "SELECT 2 AS x", dest, {"_source": "t"})  # reprocesso substitui
    assert duckdb.sql(f"SELECT x FROM '{dest.as_posix()}'").fetchall() == [(2,)]


def test_manifest_roundtrip(tmp_path: Path) -> None:
    m = Manifest(tmp_path)
    m.record(PartitionResult("psr", "periodo=2025", "x", 10, extra={"sha256": "abc"}))
    again = Manifest(tmp_path).get("periodo=2025")
    assert again is not None
    assert again["rows"] == 10
    assert again["extra"]["sha256"] == "abc"


def test_psr_bronze_select_removes_pii_and_keeps_business_fields(tmp_path: Path) -> None:
    csv = tmp_path / "psr.csv"
    csv.write_text(
        HEADER + "\n" + _row("MARIA DA SILVA", "Toledo", "-", "-") + "\n", encoding="utf-8"
    )
    df = duckdb.sql(pipelines.psr_bronze_select(csv, "s" * 32)).df()
    for col in pipelines.PSR_DROP:
        assert col not in df.columns
    assert "MARIA DA SILVA" not in df.to_csv()
    assert len(df.loc[0, "NR_DOCUMENTO_SEGURADO_HASH"]) == 64
    assert df.loc[0, "VL_LIMITE_GARANTIA"] == "50000"  # negócio continua texto, como veio
    assert df.loc[0, "_source_row"] == 1


def test_psr_hash_depends_on_salt(tmp_path: Path) -> None:
    csv = tmp_path / "psr.csv"
    csv.write_text(HEADER + "\n" + _row("X", "Toledo", "-", "-") + "\n", encoding="utf-8")

    def doc_hash(salt: str) -> str:
        df = duckdb.sql(pipelines.psr_bronze_select(csv, salt)).df()
        return df.loc[0, "NR_DOCUMENTO_SEGURADO_HASH"]

    assert doc_hash("a" * 32) != doc_hash("b" * 32)


def test_pii_salt_is_required(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AGRORISK_PII_SALT", "curto")
    with pytest.raises(RuntimeError, match="AGRORISK_PII_SALT"):
        config.pii_salt()


def test_mdcr_partitions_cover_ufs_and_years() -> None:
    parts = pipelines.mdcr_partitions(("PR", "SC"), (2023, 2024))
    assert parts == [
        {"uf": "PR", "ano": "2023"},
        {"uf": "PR", "ano": "2024"},
        {"uf": "SC", "ano": "2023"},
        {"uf": "SC", "ano": "2024"},
    ]


def test_ibge_flatten_handles_missing_microrregiao() -> None:
    df = ibge.flatten(
        [
            {
                "id": 4100103,
                "nome": "Abatiá",
                "microrregiao": {
                    "id": 41015,
                    "nome": "Cornélio Procópio",
                    "mesorregiao": {
                        "id": 4104,
                        "nome": "Norte Pioneiro",
                        "UF": {"id": 41, "sigla": "PR"},
                    },
                },
                "regiao-imediata": None,
            },
            {"id": 9999999, "nome": "Novo", "microrregiao": None},
        ]
    )
    assert df.loc[0, "uf_sigla"] == "PR"
    assert df.loc[0, "id"] == "4100103"  # texto na Bronze
    assert pd.isna(df.loc[1, "mesorregiao_id"])


def test_alert_message_identifies_task_and_never_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    ti = SimpleNamespace(dag_id="bronze_mdcr", task_id="municipal", run_id="r1", map_index=3)
    ctx = {"ti": ti, "exception": RuntimeError("boom")}
    msg = alerting.format_failure(ctx)
    assert "bronze_mdcr" in msg
    assert "municipal[3]" in msg
    assert "boom" in msg
    monkeypatch.setenv("AGRORISK_ALERT_WEBHOOK_URL", "http://127.0.0.1:9/inexistente")
    alerting.on_failure_callback(ctx)  # webhook fora do ar não pode derrubar a task
