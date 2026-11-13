{#
    Saída do modelo por cenário. Grão: município × cultura × safra de referência × cenário
    (brief). Milho soma os dois ciclos.

    - base, la_nina, el_nino: perda_esperada = MÉDIA da perda anual nos anos do cenário.
    - estresse_p95: perda_esperada = P95 da perda anual em todos os anos simulados (o ano
      ruim de 1 em 20 para aquele município).
    - perda_p95: P95 dentro dos anos de cada cenário (o "ano ruim" condicional ao cenário).
    - perda_esperada_p90_modelo: média da perda calculada com o P90 calibrado da taxa, um
      limite superior que inclui a incerteza do modelo, não só a do clima.
#}
with

simulacao as (
    select * from {{ ref('fct_score_simulacao') }}
),

anual as (
    -- soma os ciclos de cada cultura em cada ano de clima
    select
        cd_municipio_ibge, uf, cultura, safra_referencia, safra_clima,
        sum(exposicao_real)                                 as exposicao_real,
        sum(perda_bruta)                                    as perda_bruta,
        sum(perda_liquida)                                  as perda_liquida,
        sum(perda_p90)                                      as perda_p90,
        avg(taxa_perda_prevista)                            as taxa_media_ciclos
    from simulacao
    group by all
),

por_cenario as (
    select
        a.cd_municipio_ibge, a.uf, a.cultura, a.safra_referencia, c.cenario,
        count(*)                                            as anos_clima,
        any_value(a.exposicao_real)                         as exposicao_real,
        avg(a.perda_bruta)                                  as perda_media_bruta,
        quantile_cont(a.perda_bruta, 0.95)                  as perda_p95_bruta,
        avg(a.perda_liquida)                                as perda_media_liquida,
        quantile_cont(a.perda_liquida, 0.95)                as perda_p95_liquida,
        avg(a.perda_p90)                                    as perda_esperada_p90_modelo,
        avg(a.taxa_media_ciclos)                            as taxa_media_ciclos,
        quantile_cont(a.taxa_media_ciclos, 0.95)            as taxa_p95_ciclos
    from anual as a
    inner join {{ ref('int_score__cenario_anos') }} as c using (safra_clima)
    group by all
),

final as (
    select
        cd_municipio_ibge,
        uf,
        cultura,
        safra_referencia,
        cenario,
        anos_clima,
        exposicao_real,
        case when cenario = 'estresse_p95' then perda_p95_bruta else perda_media_bruta end
                                                            as perda_esperada_bruta,
        case when cenario = 'estresse_p95' then perda_p95_liquida else perda_media_liquida end
                                                            as perda_esperada_liquida,
        perda_p95_bruta,
        perda_esperada_p90_modelo,
        case
            when exposicao_real > 0
                then (case when cenario = 'estresse_p95' then perda_p95_bruta
                           else perda_media_bruta end) / exposicao_real
            -- sem crédito: média simples dos ciclos (útil para mapear o risco climático)
            when cenario = 'estresse_p95' then taxa_p95_ciclos
            else taxa_media_ciclos
        end                                                 as taxa_perda_esperada,
        {{ var('fracao_mitigada_seguro') }}                 as fracao_mitigada_seguro
    from por_cenario
)

select * from final
