"""ZARC — Tábua de Risco (MAPA): janelas de plantio por município, cultura, ciclo e solo.

Verificado em 2026-11-13 (CKAN tabua-de-risco-zoneamento-agricola-de-risco-climatico):
- Um CSV por safra ("Tábua de risco - Safra 2016/2017" ... "2026/2027") + dicionário em PDF.
- UTF-8 com BOM, separador ';', ~150 MB e ~790 mil linhas por safra, Brasil inteiro.
- dec1..dec36 = nível de risco de plantar naquele decêndio: 20, 30 ou 40 (%); 0 = não indicado.
- No Sul: "Soja" e "Milho" (1ª safra) em 1.191 municípios; "Milho 2ª Safra" só no PR (399);
  "Trigo Sequeiro" em 1.057. Grupos de ciclo I-III, solos 1-3.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import httpx

from ingestion.http import DownloadResult, download_file, get_json

CKAN_API = "https://dados.agricultura.gov.br/api/3/action/package_show"
DATASET_ID = "tabua-de-risco-zoneamento-agricola-de-risco-climatico"


@dataclass(frozen=True)
class Resource:
    name: str
    url: str
    last_modified: str | None

    @property
    def slug(self) -> str:
        return self.url.rsplit("/", 1)[-1]


def list_resources(client: httpx.Client) -> list[Resource]:
    payload = get_json(client, CKAN_API, params={"id": DATASET_ID})
    return [
        Resource(r["name"], r["url"], r.get("last_modified") or r.get("created"))
        for r in payload["result"]["resources"]
        if (r.get("format") or "").upper() == "CSV"
    ]


def resource_for_safra(resources: list[Resource], safra: str) -> Resource:
    """safra no formato 'AAAA/AAAA', como no nome do recurso."""
    wanted = f"Safra {safra}"
    for r in resources:
        if r.name.strip().endswith(wanted):
            return r
    available = sorted(r.name for r in resources)
    raise RuntimeError(f"ZARC: safra {safra!r} não encontrada. Disponíveis: {available}")


def download(client: httpx.Client, resource: Resource, raw_dir: Path) -> DownloadResult:
    return download_file(client, resource.url, raw_dir / "zarc" / resource.slug)


def read_csv_sql(path: Path | str) -> str:
    p = str(path).replace("\\", "/").replace("'", "''")
    return f"read_csv('{p}', delim=';', header=true, all_varchar=true, strict_mode=true)"
