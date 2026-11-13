"""PSR / SISSER (MAPA): apólices do Programa de Subvenção ao Prêmio do Seguro Rural.

Fonte do ALVO (indenização / importância segurada).

Descoberta verificada em 2026-11-13 (CKAN package_show id=sisser3):
- CSVs: "PSR - 2006 a 2015", "PSR - 2016 a 2024", "PSR - 2025" (+ XLSX equivalentes)
- Dicionário de dados em PDF (2022) com 38 colunas.
- Formato: ISO-8859-1, separador ';', decimal ',', CRLF, nulos como '-' ou vazio.
- Última atualização do dataset: 2025-09-03 (periodicidade declarada: anual).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import duckdb
import httpx

from ingestion.http import DownloadResult, download_file, get_json

CKAN_API = "https://dados.agricultura.gov.br/api/3/action/package_show"
DATASET_ID = "sisser3"

# Colunas com dado pessoal (nome e CPF/CNPJ parcialmente mascarado). Nunca entram em
# relatórios e serão pseudonimizadas/descartadas na ingestão Bronze (ver Fase 1).
PII_COLUMNS = frozenset({"NM_SEGURADO", "NR_DOCUMENTO_SEGURADO"})
# Coordenadas da propriedade: precisão de imóvel; tratadas como sensíveis em relatórios.
SENSITIVE_COLUMNS = PII_COLUMNS | {
    "LATITUDE", "NR_GRAU_LAT", "NR_MIN_LAT", "NR_SEG_LAT",
    "LONGITUDE", "NR_GRAU_LONG", "NR_MIN_LONG", "NR_SEG_LONG",
    "NR_DECIMAL_LATITUDE", "NR_DECIMAL_LONGITUDE",
}  # fmt: skip


@dataclass(frozen=True)
class Resource:
    name: str
    format: str
    url: str
    last_modified: str | None

    @property
    def slug(self) -> str:
        """Nome de arquivo estável derivado da URL (ex.: dados_abertos_psr_2025csv.csv)."""
        return self.url.rsplit("/", 1)[-1]


def list_resources(client: httpx.Client) -> list[Resource]:
    payload = get_json(client, CKAN_API, params={"id": DATASET_ID})
    if not payload.get("success"):
        raise RuntimeError(f"CKAN retornou success=false para {DATASET_ID}")
    return [
        Resource(
            name=r["name"],
            format=(r.get("format") or "").upper(),
            url=r["url"],
            last_modified=r.get("last_modified") or r.get("created"),
        )
        for r in payload["result"]["resources"]
    ]


def csv_resources(resources: list[Resource]) -> list[Resource]:
    return [r for r in resources if r.format == "CSV" and r.name.upper().startswith("PSR")]


def download_resource(client: httpx.Client, resource: Resource, raw_dir: Path) -> DownloadResult:
    return download_file(client, resource.url, raw_dir / "psr" / resource.slug)


def period_from_name(name: str) -> str:
    """'PSR - 2006 a 2015' -> '2006_2015'; 'PSR - 2025' -> '2025'."""
    years = re.findall(r"\d{4}", name)
    if not years:
        raise ValueError(f"Nome de recurso sem ano: {name!r}")
    return "_".join(years)


def transcode_latin1_to_utf8(src: Path, dst: Path, chunk_size: int = 1 << 24) -> Path:
    """Reescreve o CSV em UTF-8 decodificando cada byte como Latin-1.

    Por que: os arquivos são majoritariamente ISO-8859-1, mas trazem trechos já em UTF-8
    (ex.: b'JO\\xc3\\x83O' = "JOÃƒO", texto duplamente codificado) e bytes de controle C1
    (0x80-0x9F) que o leitor latin-1 do DuckDB rejeita. Latin-1 mapeia os 256 bytes 1:1,
    então a conversão é sem perda e reversível; o mojibake é corrigido na Silver.
    Ler em blocos é seguro porque Latin-1 tem 1 byte por caractere.
    """
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_suffix(dst.suffix + ".part")
    with src.open("rb") as fin, tmp.open("w", encoding="utf-8", newline="") as fout:
        while chunk := fin.read(chunk_size):
            fout.write(chunk.decode("latin-1"))
    tmp.replace(dst)
    return dst


def read_csv_sql(path: Path | str) -> str:
    """Expressão DuckDB que lê um CSV do PSR (já transcodificado) como veio: tudo VARCHAR.

    Tipar na Bronze esconderia problemas (ex.: '-' como nulo, decimal com vírgula);
    a tipagem é responsabilidade da Silver, onde fica testada e documentada.
    """
    p = str(path).replace("\\", "/").replace("'", "''")
    return (
        f"read_csv('{p}', delim=';', header=true, all_varchar=true, quote='\"', "
        "strict_mode=true, filename=true)"
    )


def connect() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    con.execute("SET memory_limit='4GB'")
    return con
