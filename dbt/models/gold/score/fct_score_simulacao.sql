{#
    Perda simulada por município × ciclo × ano de clima, para a safra de referência.
    perda_bruta = exposição × taxa prevista com o clima daquele ano.
    perda_liquida = perda_bruta × (1 - var('fracao_mitigada_seguro')).
    perda_p90 = exposição × P90 calibrado da taxa (incerteza do modelo), limitado a 100%.
    Municípios sem crédito da cultura ficam com exposição 0 (a taxa continua útil para mapas).
#}
with

simulacao as (
    select
        cd_municipio_ibge,
        ciclo,
        cultura,
        safra_referencia::integer                           as safra_referencia,
        safra_clima::integer                                as safra_clima,
        fase_enso_clima,
        taxa_perda_prevista,
        least(taxa_perda_p90, 1.0)                          as taxa_perda_p90,
        modelo,
        modelo_p90,
        cast(dt_score as timestamp)                         as dt_score
    from {{ source('ml', 'score_simulacao') }}
    where safra_ref::integer = {{ var('safra_referencia') }}
),

exposicao as (
    select * from {{ ref('int_score__exposicao_ciclo') }}
),

final as (
    select
        s.*,
        m.uf,
        coalesce(e.exposicao_real, 0)                       as exposicao_real,
        e.origem_alocacao,
        coalesce(e.exposicao_real, 0) * s.taxa_perda_prevista
                                                            as perda_bruta,
        coalesce(e.exposicao_real, 0) * s.taxa_perda_prevista
            * (1 - {{ var('fracao_mitigada_seguro') }})     as perda_liquida,
        coalesce(e.exposicao_real, 0) * s.taxa_perda_p90    as perda_p90,
        {{ var('fracao_mitigada_seguro') }}                 as fracao_mitigada_seguro
    from simulacao as s
    inner join {{ ref('dim_municipio') }} as m using (cd_municipio_ibge)
    left join exposicao as e using (cd_municipio_ibge, ciclo)
)

select * from final
