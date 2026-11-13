"""CLI de ingestão Bronze (o mesmo código que as DAGs executam).

uv run python -m ingestion.run psr [--force] [--reuse-raw]
uv run python -m ingestion.run mdcr [--ufs PR SC] [--anos 2022 2023]
uv run python -m ingestion.run ipca
uv run python -m ingestion.run ibge
"""

from __future__ import annotations

import argparse
import logging
import sys

from ingestion import config, pipelines

log = logging.getLogger("ingestion.run")


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    parser = argparse.ArgumentParser(description="Ingestão Bronze do AgroRisk")
    sub = parser.add_subparsers(dest="fonte", required=True)
    p_psr = sub.add_parser("psr")
    p_psr.add_argument("--force", action="store_true")
    p_psr.add_argument("--reuse-raw", action="store_true", help="usa CSV já baixado em data/raw")
    p_mdcr = sub.add_parser("mdcr")
    p_mdcr.add_argument("--ufs", nargs="+", default=list(config.UFS_ESCOPO))
    p_mdcr.add_argument("--anos", nargs="+", type=int, default=None)
    p_mdcr.add_argument("--sem-reconciliacao", action="store_true")
    sub.add_parser("ipca")
    sub.add_parser("ibge")
    args = parser.parse_args(argv)

    if args.fonte == "psr":
        for r in pipelines.ingest_psr(force=args.force, reuse_raw=args.reuse_raw):
            log.info("%s %s: %d linhas%s", r.source, r.partition, r.rows, " (pulado)" * r.skipped)
    elif args.fonte == "mdcr":
        anos = tuple(args.anos) if args.anos else None
        failures = []
        for part in pipelines.mdcr_partitions(tuple(args.ufs), anos):
            try:
                r = pipelines.ingest_mdcr_partition(**part)
                log.info("mdcr %s: %d linhas", r.partition, r.rows)
                if not args.sem_reconciliacao:
                    r2 = pipelines.ingest_mdcr_uf_partition(**part)
                    log.info("mdcr_uf %s: %d linhas", r2.partition, r2.rows)
            except Exception as exc:  # segue para as demais partições e reporta no fim
                log.error("mdcr %s falhou: %s", part, exc)
                failures.append(part)
        if failures:
            log.error("Partições com falha: %s", failures)
            return 1
    elif args.fonte == "ipca":
        r = pipelines.ingest_ipca()
        log.info("ipca: %d linhas", r.rows)
    elif args.fonte == "ibge":
        for r in pipelines.ingest_ibge_municipios():
            log.info("ibge %s: %d linhas", r.partition, r.rows)
    return 0


if __name__ == "__main__":
    sys.exit(main())
