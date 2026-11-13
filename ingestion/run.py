"""CLI de ingestão Bronze (o mesmo código que as DAGs executam).

uv run python -m ingestion.run psr [--force] [--reuse-raw]
uv run python -m ingestion.run mdcr [--ufs PR SC] [--anos 2022 2023]
uv run python -m ingestion.run ipca | ibge | ibge_malha | oni | bioma | pam
uv run python -m ingestion.run clima [--force] [--workers 4] [--limite N]
uv run python -m ingestion.run zarc [--safra 2025/2026] [--force]
"""

from __future__ import annotations

import argparse
import logging
import sys
from collections.abc import Callable

from ingestion import config, pipelines
from ingestion import pipelines_clima as pc
from ingestion import pipelines_estrutura as pe

log = logging.getLogger("ingestion.run")


def _psr(a: argparse.Namespace) -> int:
    for r in pipelines.ingest_psr(force=a.force, reuse_raw=a.reuse_raw):
        log.info("%s %s: %d linhas%s", r.source, r.partition, r.rows, " (pulado)" * r.skipped)
    return 0


def _mdcr(a: argparse.Namespace) -> int:
    anos = tuple(a.anos) if a.anos else None
    falhas = []
    for part in pipelines.mdcr_partitions(tuple(a.ufs), anos):
        try:
            r = pipelines.ingest_mdcr_partition(**part)
            log.info("mdcr %s: %d linhas", r.partition, r.rows)
            if not a.sem_reconciliacao:
                r2 = pipelines.ingest_mdcr_uf_partition(**part)
                log.info("mdcr_uf %s: %d linhas", r2.partition, r2.rows)
        except Exception as exc:  # segue para as demais partições e reporta no fim
            log.error("mdcr %s falhou: %s", part, exc)
            falhas.append(part)
    if falhas:
        log.error("Partições com falha: %s", falhas)
        return 1
    return 0


def _clima(a: argparse.Namespace) -> int:
    rs = pc.ingest_power(force=a.force, workers=a.workers, limite=a.limite)
    log.info("clima: %d municípios gravados, %d linhas", len(rs), sum(r.rows for r in rs))
    return 0


def _zarc(a: argparse.Namespace) -> int:
    r = pc.ingest_zarc(a.safra, force=a.force)
    log.info("zarc %s: %d linhas%s", r.partition, r.rows, " (pulado)" * r.skipped)
    return 0


def _simples(nome: str, fn: Callable[[], object]) -> Callable[[argparse.Namespace], int]:
    def handler(_: argparse.Namespace) -> int:
        resultado = fn()
        itens = resultado if isinstance(resultado, list) else [resultado]
        for r in itens:
            log.info("%s %s: %d linhas", nome, r.partition, r.rows)
        return 0

    return handler


HANDLERS: dict[str, Callable[[argparse.Namespace], int]] = {
    "psr": _psr,
    "mdcr": _mdcr,
    "clima": _clima,
    "zarc": _zarc,
    "ipca": _simples("ipca", pipelines.ingest_ipca),
    "ibge": _simples("ibge", pipelines.ingest_ibge_municipios),
    "ibge_malha": _simples("malha", pc.ingest_ibge_malha),
    "oni": _simples("oni", pc.ingest_oni),
    "bioma": _simples("bioma", pe.ingest_bioma),
    "pam": _simples("pam", pe.ingest_pam),
}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Ingestão Bronze do AgroRisk")
    sub = parser.add_subparsers(dest="fonte", required=True)
    p = sub.add_parser("psr")
    p.add_argument("--force", action="store_true")
    p.add_argument("--reuse-raw", action="store_true", help="usa CSV já baixado em data/raw")
    p = sub.add_parser("mdcr")
    p.add_argument("--ufs", nargs="+", default=list(config.UFS_ESCOPO))
    p.add_argument("--anos", nargs="+", type=int, default=None)
    p.add_argument("--sem-reconciliacao", action="store_true")
    p = sub.add_parser("clima", help="NASA POWER diário por município")
    p.add_argument("--force", action="store_true")
    p.add_argument("--workers", type=int, default=4)
    p.add_argument("--limite", type=int, default=None, help="só N municípios (teste)")
    p = sub.add_parser("zarc")
    p.add_argument("--safra", default=config.ZARC_SAFRA_REFERENCIA)
    p.add_argument("--force", action="store_true")
    for nome in ("ipca", "ibge", "ibge_malha", "oni", "bioma", "pam"):
        sub.add_parser(nome)
    return parser


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    args = build_parser().parse_args(argv)
    return HANDLERS[args.fonte](args)


if __name__ == "__main__":
    sys.exit(main())
