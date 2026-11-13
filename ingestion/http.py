"""Cliente HTTP com retry exponencial e download em streaming com hash.

Por que um módulo próprio: as duas primeiras fontes já mostraram comportamentos que
precisam ser tratados em um único lugar:
- o portal do MAPA bloqueia User-Agents de bibliotecas HTTP;
- a API Olinda (BCB) devolve HTTP 500 intermitente com corpo curto "Erro desconhecido".
"""

from __future__ import annotations

import hashlib
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx
from tenacity import (
    before_sleep_log,
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
    wait_random,
)

from ingestion.config import HTTP_TIMEOUT_S, USER_AGENT

log = logging.getLogger(__name__)

_RETRYABLE_STATUS = {429, 500, 502, 503, 504}


class RetryableHTTPError(Exception):
    """Erro transitório do servidor (5xx/429) que vale a pena tentar de novo."""


def make_client(timeout_s: float = HTTP_TIMEOUT_S) -> httpx.Client:
    return httpx.Client(
        headers={"User-Agent": USER_AGENT},
        timeout=httpx.Timeout(timeout_s, connect=30.0),
        follow_redirects=True,
    )


def _raise_for_status(resp: httpx.Response) -> None:
    if resp.status_code in _RETRYABLE_STATUS:
        raise RetryableHTTPError(f"{resp.status_code} em {resp.url}: {resp.text[:200]!r}")
    resp.raise_for_status()


# O Olinda falha em ~0,1 s (não é sobrecarga: parece nó ruim atrás do balanceador) e a
# mesma consulta costuma passar na tentativa seguinte. Por isso: espera inicial curta e
# muitas tentativas, com teto de 60 s para não martelar o serviço.
_retry = retry(
    retry=retry_if_exception_type((RetryableHTTPError, httpx.TransportError)),
    # wait_exponential + wait_random existem em todas as versões 9.x (a imagem do Airflow
    # fixa tenacity 9.1.4 pelos constraints; o host pode ter uma mais nova).
    wait=wait_exponential(multiplier=2, max=60) + wait_random(0, 2),
    stop=stop_after_attempt(10),
    before_sleep=before_sleep_log(log, logging.WARNING),
    reraise=True,
)


@_retry
def get_json(client: httpx.Client, url: str, params: dict[str, str] | None = None) -> Any:
    resp = client.get(url, params=params)
    _raise_for_status(resp)
    return resp.json()


@_retry
def get_text(client: httpx.Client, url: str, params: dict[str, str] | None = None) -> str:
    resp = client.get(url, params=params)
    _raise_for_status(resp)
    return resp.text


@dataclass(frozen=True)
class DownloadResult:
    path: Path
    sha256: str
    size_bytes: int
    etag: str | None
    last_modified: str | None


def sha256_file(path: Path) -> str:
    sha = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(1 << 20):
            sha.update(chunk)
    return sha.hexdigest()


def local_file_result(path: Path) -> DownloadResult:
    """DownloadResult de um arquivo já presente em disco (sem metadados HTTP)."""
    return DownloadResult(path, sha256_file(path), path.stat().st_size, None, None)


@_retry
def download_file(client: httpx.Client, url: str, dest: Path) -> DownloadResult:
    """Baixa em streaming para `dest` (via arquivo .part) calculando o SHA-256."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    sha = hashlib.sha256()
    size = 0
    with client.stream("GET", url) as resp:
        _raise_for_status(resp)
        content_type = resp.headers.get("content-type", "")
        if "text/html" in content_type:
            # WAF/página de erro disfarçada de 200: não salvar lixo como se fosse dado.
            raise RuntimeError(f"Esperava arquivo, recebi HTML de {url}")
        with tmp.open("wb") as fh:
            for chunk in resp.iter_bytes(chunk_size=1 << 20):
                fh.write(chunk)
                sha.update(chunk)
                size += len(chunk)
        etag = resp.headers.get("etag")
        last_modified = resp.headers.get("last-modified")
    tmp.replace(dest)
    return DownloadResult(dest, sha.hexdigest(), size, etag, last_modified)
