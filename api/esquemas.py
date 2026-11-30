"""Contratos de entrada e saída da API (Pydantic). Valores monetários em R$ do mês-base."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

Cenario = Literal["base", "la_nina", "el_nino", "estresse_p95"]
Cultura = Literal["soja", "milho", "trigo"]
CulturaOuTodas = Literal["soja", "milho", "trigo", "todas"]
Nivel = Literal["PR", "SC", "RS", "SUL"]
UF = Literal["PR", "SC", "RS"]
Faixa = Literal["baixa", "moderada", "alta", "muito_alta"]


class Saude(BaseModel):
    status: Literal["ok", "sem_snapshot"]
    snapshot_id: str | None = None
    gerado_em: str | None = None
    idade_horas: float | None = None
    safra_referencia: int | None = None
    modelo: str | None = None
    modelo_p90: str | None = None
    monitoramento_status: str | None = None


class CenarioInfo(BaseModel):
    cenario: Cenario
    nm_cenario: str
    ordem: int
    descricao: str


class Municipio(BaseModel):
    cd_municipio_ibge: str = Field(examples=["4104808"])
    nm_municipio: str
    uf: UF
    nm_mesorregiao: str | None = None
    bioma: str | None = None


class RiscoCenario(BaseModel):
    cultura: Cultura
    cenario: Cenario
    nm_cenario: str
    anos_clima: int
    exposicao_real: float
    taxa_perda_esperada: float
    perda_esperada_bruta: float
    perda_esperada_liquida: float
    perda_p95_bruta: float | None
    perda_esperada_p90_modelo: float | None
    variacao_vs_base: float | None
    ranking_perda: int | None


class RiscoMunicipio(BaseModel):
    municipio: Municipio
    safra_referencia: int
    fracao_mitigada_seguro: float
    itens: list[RiscoCenario]


class RiscoCarteira(BaseModel):
    cenario: Cenario
    nivel: Nivel
    cultura: CulturaOuTodas
    anos_clima: int
    municipios_com_credito: int
    exposicao_real: float
    perda_esperada_bruta: float
    perda_esperada_liquida: float
    taxa_perda_esperada: float
    perda_p95_diversificada: float | None
    soma_p95_municipal: float | None
    beneficio_diversificacao: float | None
    concentracao_top10: float | None


class ItemRanking(BaseModel):
    posicao: int
    cd_municipio_ibge: str
    nm_municipio: str
    uf: UF
    cultura: CulturaOuTodas
    exposicao_real: float
    taxa_perda_esperada: float | None
    perda_esperada_bruta: float


class OperacaoEntrada(BaseModel):
    cd_municipio_ibge: str = Field(pattern=r"^\d{7}$", examples=["4104808"])
    cultura: Cultura
    valor_credito: float = Field(gt=0, le=1e10, description="Valor do custeio, em R$.")
    fracao_mitigada_seguro: float = Field(
        0.0, ge=0, le=1, description="Fração da perda coberta por seguro (0 = sem seguro)."
    )


class AvaliacaoCenarioSaida(BaseModel):
    cenario: Cenario
    nm_cenario: str
    taxa_perda_esperada: float
    perda_esperada_bruta: float
    perda_esperada_liquida: float
    perda_esperada_p90_modelo: float | None


class AvaliacaoOperacao(BaseModel):
    cd_municipio_ibge: str
    nm_municipio: str
    uf: UF
    cultura: Cultura
    valor_credito: float
    fracao_mitigada_seguro: float
    faixa_risco: Faixa = Field(
        description="Pela taxa no cenário base, frente aos municípios com crédito da cultura."
    )
    percentil_taxa_base: float
    cenarios: list[AvaliacaoCenarioSaida]
    observacoes: list[str]
    snapshot_id: str
    modelo: str | None
