"""Regras de avaliação de uma operação de crédito (puras, sem I/O: testáveis e reutilizadas
pela API e pelo dashboard, que assim dão sempre o mesmo número)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from servico import config


@dataclass(frozen=True)
class AvaliacaoCenario:
    cenario: str
    nm_cenario: str
    taxa_perda_esperada: float
    perda_esperada_bruta: float
    perda_esperada_liquida: float
    perda_esperada_p90_modelo: float | None


@dataclass(frozen=True)
class Avaliacao:
    cd_municipio_ibge: str
    nm_municipio: str
    uf: str
    cultura: str
    valor_credito: float
    fracao_mitigada_seguro: float
    faixa_risco: str
    percentil_taxa_base: float
    cenarios: list[AvaliacaoCenario]
    observacoes: list[str] = field(default_factory=list)


def limiares_faixa(
    taxas_base: pd.Series, percentis: Sequence[float] = config.PERCENTIS_FAIXA
) -> tuple[float, ...]:
    """Cortes das faixas: percentis da taxa base entre os municípios com crédito da cultura."""
    return tuple(float(x) for x in np.quantile(taxas_base.to_numpy(float), percentis))


def classificar(taxa: float, limiares: Sequence[float]) -> str:
    """Faixa de risco pela posição da taxa nos cortes (limite inferior fechado)."""
    return config.NOMES_FAIXA[int(np.searchsorted(np.asarray(limiares), taxa, side="right"))]


def avaliar_operacao(
    linhas: pd.DataFrame,
    valor_credito: float,
    fracao_mitigada_seguro: float,
    taxas_base_cultura: pd.Series,
) -> Avaliacao:
    """Perda esperada de uma operação nova, por cenário.

    `linhas`: as 4 linhas de risco_cenarios do município × cultura. A operação herda a taxa
    esperada do município × cultura (no milho, a mistura de 1ª e 2ª safra do município). O
    P90 do modelo só existe onde há crédito (a taxa P90 vem da perda P90 / exposição)."""
    if not 0 <= fracao_mitigada_seguro <= 1:
        raise ValueError("fracao_mitigada_seguro deve estar em [0, 1]")
    if valor_credito <= 0:
        raise ValueError("valor_credito deve ser positivo")
    linhas = linhas.sort_values("ordem_cenario")
    primeira = linhas.iloc[0]
    exposicao = float(primeira["exposicao_real"])
    observacoes: list[str] = []
    if exposicao <= 0:
        observacoes.append(
            "Município sem crédito desta cultura na safra de referência: a taxa é a média "
            "simples dos ciclos e não há P90 do modelo."
        )
    if primeira["cultura"] == "milho":
        observacoes.append(
            "Milho: a taxa mistura 1ª e 2ª safra na proporção da área do município (PAM)."
        )
    cenarios = []
    for _, r in linhas.iterrows():
        taxa = float(r["taxa_perda_esperada"])
        bruta = valor_credito * taxa
        p90 = (
            valor_credito * float(r["perda_esperada_p90_modelo"]) / exposicao
            if exposicao > 0 and pd.notna(r["perda_esperada_p90_modelo"])
            else None
        )
        cenarios.append(
            AvaliacaoCenario(
                cenario=str(r["cenario"]),
                nm_cenario=str(r["nm_cenario"]),
                taxa_perda_esperada=taxa,
                perda_esperada_bruta=bruta,
                perda_esperada_liquida=bruta * (1 - fracao_mitigada_seguro),
                perda_esperada_p90_modelo=p90,
            )
        )
    taxa_base = next(c.taxa_perda_esperada for c in cenarios if c.cenario == "base")
    return Avaliacao(
        cd_municipio_ibge=str(primeira["cd_municipio_ibge"]),
        nm_municipio=str(primeira["nm_municipio"]),
        uf=str(primeira["uf"]),
        cultura=str(primeira["cultura"]),
        valor_credito=valor_credito,
        fracao_mitigada_seguro=fracao_mitigada_seguro,
        faixa_risco=classificar(taxa_base, limiares_faixa(taxas_base_cultura)),
        percentil_taxa_base=float((taxas_base_cultura.to_numpy(float) <= taxa_base).mean()),
        cenarios=cenarios,
        observacoes=observacoes,
    )
