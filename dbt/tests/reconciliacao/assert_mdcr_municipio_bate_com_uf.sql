{{ config(tags=['reconciliacao_fonte']) }}
{#
    Completude da ingestão da MDCR: a soma municipal por UF × ano × mês × produto tem que
    bater com o recurso agregado por UF da própria API (CusteioRegiaoUFProduto).
    Pega partição truncada ou perdida em silêncio. Tolerância: var('tolerancia_reconciliacao_mdcr').
    Tag reconciliacao_fonte: precisa da base completa (excluída no CI, que roda sobre amostra).
#}
{% set tolerancia = var('tolerancia_reconciliacao_mdcr', 0.005) %}

with

municipal as (
    select uf, ano_emissao, mes_emissao, nm_produto, sum(vl_custeio) as vl_municipal
    from {{ ref('stg_mdcr__custeio_municipio') }}
    group by all
),

estadual as (
    select uf, ano_emissao, mes_emissao, nm_produto, sum(vl_custeio) as vl_estadual
    from {{ ref('stg_mdcr__custeio_uf') }}
    group by all
),

comparado as (
    select
        coalesce(m.uf, e.uf)                    as uf,
        coalesce(m.ano_emissao, e.ano_emissao)  as ano_emissao,
        coalesce(m.mes_emissao, e.mes_emissao)  as mes_emissao,
        coalesce(m.nm_produto, e.nm_produto)    as nm_produto,
        coalesce(m.vl_municipal, 0)             as vl_municipal,
        coalesce(e.vl_estadual, 0)              as vl_estadual
    from municipal as m
    full outer join estadual as e
        using (uf, ano_emissao, mes_emissao, nm_produto)
)

select *, vl_municipal - vl_estadual as diferenca
from comparado
where abs(vl_municipal - vl_estadual) > {{ tolerancia }} * greatest(vl_estadual, 1000)
