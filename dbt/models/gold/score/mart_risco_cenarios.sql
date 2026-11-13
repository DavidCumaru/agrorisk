{#
    Base de BI e mapas dos cenários. Grão: município × cultura × cenário (safra de referência).
    fct_score_risco com os atributos do município desnormalizados, o nome do cenário, a
    variação frente ao cenário base e a posição do município no ranking de perda esperada.
#}
with

risco as (
    select * from {{ ref('fct_score_risco') }}
),

base as (
    select cd_municipio_ibge, cultura, perda_esperada_bruta as perda_base
    from risco
    where cenario = 'base'
),

final as (
    select
        r.cd_municipio_ibge,
        m.nm_municipio,
        r.uf,
        m.nm_mesorregiao,
        m.bioma,
        m.ponto_lat,
        m.ponto_lon,
        r.cultura,
        r.safra_referencia,
        r.cenario,
        c.nm_cenario,
        c.ordem                                             as ordem_cenario,
        r.anos_clima,
        r.exposicao_real,
        r.taxa_perda_esperada,
        r.perda_esperada_bruta,
        r.perda_esperada_liquida,
        r.perda_p95_bruta,
        r.perda_esperada_p90_modelo,
        r.perda_esperada_bruta / nullif(b.perda_base, 0) - 1   as variacao_vs_base,
        case when r.exposicao_real > 0 then
            row_number() over (partition by r.cenario, r.cultura, (r.exposicao_real > 0)
                               order by r.perda_esperada_bruta desc)
        end                                                 as ranking_perda,
        r.fracao_mitigada_seguro
    from risco as r
    inner join {{ ref('dim_municipio') }} as m using (cd_municipio_ibge)
    inner join {{ ref('dim_cenario') }} as c using (cenario)
    left join base as b using (cd_municipio_ibge, cultura)
)

select * from final
