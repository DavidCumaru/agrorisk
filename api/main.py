"""API de risco climático da carteira de crédito rural.

    uv run uvicorn api.main:app --reload        # docs interativas em http://localhost:8000/docs

Somente leitura, sobre o snapshot publicado pela DAG score_risco (servico.snapshot). Toda
resposta leva o cabeçalho X-AgroRisk-Snapshot com o id do snapshot usado: um número citado
num comitê de crédito pode ser rastreado até a versão do modelo e dos dados.

Autenticação: se AGRORISK_API_KEY estiver definida, as rotas exigem o cabeçalho X-API-Key
(a /saude fica aberta para health checks). Sem a variável, a API é aberta (uso local).
"""

from __future__ import annotations

import os
import secrets
from dataclasses import asdict
from datetime import UTC, datetime
from typing import Annotated, Any

import pandas as pd
from fastapi import APIRouter, Depends, FastAPI, Header, HTTPException, Query, Request, Response
from fastapi.responses import JSONResponse

from api import esquemas as e
from servico.repositorio import NaoEncontrado, Repositorio, SnapshotIndisponivel

DESCRICAO = (
    "Perda climática esperada sobre o crédito de custeio (soja, milho, trigo; PR, SC, RS) "
    "por município, cultura e cenário (base, La Niña, El Niño, estresse P95). Os valores "
    "subestimam os extremos (o modelo previu 64% da perda da seca de 2021/22) e a taxa de "
    "perda do seguro é um proxy de choque de renda, não de inadimplência."
)


def _registros(df: pd.DataFrame) -> list[dict[str, Any]]:
    """DataFrame -> dicts com NaN virando None (JSON não tem NaN)."""
    return df.astype(object).where(df.notna(), None).to_dict("records")


rotas = APIRouter()


def repo(request: Request) -> Repositorio:
    return request.app.state.repo


def autenticar(x_api_key: Annotated[str | None, Header()] = None) -> None:
    esperada = os.getenv("AGRORISK_API_KEY")
    if esperada and not (x_api_key and secrets.compare_digest(x_api_key, esperada)):
        raise HTTPException(status_code=401, detail="X-API-Key ausente ou inválida")


def carimbar(response: Response, r: Annotated[Repositorio, Depends(repo)]) -> Repositorio:
    response.headers["X-AgroRisk-Snapshot"] = r.dados().sid
    return r


Repo = Annotated[Repositorio, Depends(carimbar)]
protegido = [Depends(autenticar)]


@rotas.get("/saude", response_model=e.Saude, tags=["operação"])
def saude(r: Annotated[Repositorio, Depends(repo)]) -> e.Saude:
    try:
        m = r.manifest()
    except SnapshotIndisponivel:
        return e.Saude(status="sem_snapshot")
    gerado = datetime.fromisoformat(m["gerado_em"])
    idade = (datetime.now(UTC) - gerado).total_seconds() / 3600
    return e.Saude(
        status="ok",
        snapshot_id=m["snapshot_id"],
        gerado_em=m["gerado_em"],
        idade_horas=round(idade, 2),
        safra_referencia=m["safra_referencia"],
        modelo=m.get("modelo"),
        modelo_p90=m.get("modelo_p90"),
        monitoramento_status=m.get("monitoramento_status"),
    )


@rotas.get(
    "/cenarios", response_model=list[e.CenarioInfo], tags=["referência"], dependencies=protegido
)
def cenarios(r: Repo) -> list[dict[str, Any]]:
    return _registros(r.cenarios())


@rotas.get(
    "/municipios", response_model=list[e.Municipio], tags=["referência"], dependencies=protegido
)
def municipios(
    r: Repo,
    busca: Annotated[str | None, Query(min_length=2, description="Parte do nome.")] = None,
    uf: e.UF | None = None,
    limite: Annotated[int, Query(ge=1, le=1200)] = 20,
) -> list[dict[str, Any]]:
    return _registros(r.municipios(busca, uf, limite))


@rotas.get(
    "/municipios/{cd_municipio_ibge}/risco",
    response_model=e.RiscoMunicipio,
    tags=["risco"],
    dependencies=protegido,
)
def risco_municipio(
    r: Repo, cd_municipio_ibge: str, cultura: e.Cultura | None = None
) -> dict[str, Any]:
    linhas = r.risco_municipio(cd_municipio_ibge, cultura)
    m = r.manifest()
    return {
        "municipio": _registros(r.municipio(cd_municipio_ibge).to_frame().T)[0],
        "safra_referencia": m["safra_referencia"],
        "fracao_mitigada_seguro": m["fracao_mitigada_seguro"],
        "itens": _registros(linhas),
    }


@rotas.get(
    "/carteira/risco", response_model=list[e.RiscoCarteira], tags=["risco"], dependencies=protegido
)
def risco_carteira(
    r: Repo, nivel: e.Nivel = "SUL", cultura: e.CulturaOuTodas = "todas"
) -> list[dict[str, Any]]:
    return _registros(r.risco_carteira(nivel, cultura))


@rotas.get(
    "/carteira/ranking", response_model=list[e.ItemRanking], tags=["risco"], dependencies=protegido
)
def ranking(
    r: Repo,
    cenario: e.Cenario = "base",
    cultura: e.CulturaOuTodas = "todas",
    uf: e.UF | None = None,
    limite: Annotated[int, Query(ge=1, le=500)] = 20,
) -> list[dict[str, Any]]:
    return _registros(r.ranking(cenario, cultura, uf, limite))


@rotas.post(
    "/operacoes/avaliar",
    response_model=e.AvaliacaoOperacao,
    tags=["decisão"],
    dependencies=protegido,
)
def avaliar(r: Repo, op: e.OperacaoEntrada) -> dict[str, Any]:
    a = r.avaliar_operacao(
        op.cd_municipio_ibge, op.cultura, op.valor_credito, op.fracao_mitigada_seguro
    )
    m = r.manifest()
    return {
        **asdict(a),
        "snapshot_id": m["snapshot_id"],
        "modelo": m.get("modelo"),
    }


async def _sem_snapshot(_: Request, exc: SnapshotIndisponivel) -> JSONResponse:
    return JSONResponse(status_code=503, content={"detail": str(exc)})


async def _nao_encontrado(_: Request, exc: NaoEncontrado) -> JSONResponse:
    return JSONResponse(status_code=404, content={"detail": f"não encontrado: {exc.args[0]}"})


def criar_app(repositorio: Repositorio | None = None) -> FastAPI:
    app = FastAPI(title="AgroRisk API", version="1.0.0", description=DESCRICAO)
    app.state.repo = repositorio or Repositorio()
    app.add_exception_handler(SnapshotIndisponivel, _sem_snapshot)
    app.add_exception_handler(NaoEncontrado, _nao_encontrado)
    app.include_router(rotas)
    return app


app = criar_app()
