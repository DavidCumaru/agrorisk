{#
    Risco agregado da carteira. Grão: cenário × nível (PR, SC, RS ou SUL) × cultura (soja,
    milho, trigo ou todas).

    perda_p95_diversificada: P95 da perda AGREGADA ano a ano (soma primeiro, quantil depois).
    soma_p95_municipal: soma dos P95 de cada município (quantil primeiro, soma depois).
    A diferença é o benefício de diversificação: os municípios não têm o ano ruim ao mesmo
    tempo. No Sul ele é pequeno, porque a seca é regional; é exatamente o risco sistêmico que
    um limite por município sozinho não controla.

    concentracao_top10: fração da perda esperada que está nos 10% de municípios (com crédito)
    de maior perda esperada.
#}
with

simulacao as (
    select s.*, c.cenario
    from {{ ref('fct_score_simulacao') }} as s
    inner join {{ ref('int_score__cenario_anos') }} as c using (safra_clima)
),

anual as (
    select
        cenario,
        safra_clima,
        coalesce(uf, 'SUL')                                 as nivel,
        coalesce(cultura, 'todas')                          as cultura,
        sum(exposicao_real)                                 as exposicao_real,
        sum(perda_bruta)                                    as perda_bruta,
        sum(perda_liquida)                                  as perda_liquida
    from simulacao
    group by grouping sets (
        (cenario, safra_clima, uf, cultura),
        (cenario, safra_clima, uf),
        (cenario, safra_clima, cultura),
        (cenario, safra_clima)
    )
),

agregado as (
    select
        cenario,
        nivel,
        cultura,
        count(*)                                            as anos_clima,
        any_value(exposicao_real)                           as exposicao_real,
        case when cenario = 'estresse_p95' then quantile_cont(perda_bruta, 0.95)
             else avg(perda_bruta) end                      as perda_esperada_bruta,
        case when cenario = 'estresse_p95' then quantile_cont(perda_liquida, 0.95)
             else avg(perda_liquida) end                    as perda_esperada_liquida,
        quantile_cont(perda_bruta, 0.95)                    as perda_p95_diversificada
    from anual
    group by cenario, nivel, cultura
),

municipal as (
    select cenario, cd_municipio_ibge, uf, cultura, perda_esperada_bruta, perda_p95_bruta
    from {{ ref('fct_score_risco') }}
    where exposicao_real > 0
),

niveis as (
    select cenario, cd_municipio_ibge, uf as nivel, cultura, perda_esperada_bruta, perda_p95_bruta
    from municipal
    union all
    select cenario, cd_municipio_ibge, 'SUL', cultura, perda_esperada_bruta, perda_p95_bruta
    from municipal
    union all
    select cenario, cd_municipio_ibge, uf, 'todas', sum(perda_esperada_bruta), sum(perda_p95_bruta)
    from municipal group by cenario, cd_municipio_ibge, uf
    union all
    select cenario, cd_municipio_ibge, 'SUL', 'todas', sum(perda_esperada_bruta), sum(perda_p95_bruta)
    from municipal group by cenario, cd_municipio_ibge
),

ranqueado as (
    select
        *,
        row_number() over (partition by cenario, nivel, cultura
                           order by perda_esperada_bruta desc)      as posicao,
        count(*) over (partition by cenario, nivel, cultura)        as municipios
    from niveis
),

concentracao as (
    select
        cenario, nivel, cultura,
        any_value(municipios)                               as municipios_com_credito,
        sum(perda_p95_bruta)                                as soma_p95_municipal,
        sum(perda_esperada_bruta) filter (where posicao <= ceil(0.1 * municipios))
            / nullif(sum(perda_esperada_bruta), 0)          as concentracao_top10
    from ranqueado
    group by cenario, nivel, cultura
),

final as (
    select
        a.cenario,
        a.nivel,
        a.cultura,
        a.anos_clima,
        c.municipios_com_credito,
        a.exposicao_real,
        a.perda_esperada_bruta,
        a.perda_esperada_liquida,
        a.perda_esperada_bruta / nullif(a.exposicao_real, 0) as taxa_perda_esperada,
        a.perda_p95_diversificada,
        c.soma_p95_municipal,
        1 - a.perda_p95_diversificada / nullif(c.soma_p95_municipal, 0)
                                                            as beneficio_diversificacao,
        c.concentracao_top10,
        {{ var('safra_referencia') }}                       as safra_referencia,
        {{ var('fracao_mitigada_seguro') }}                 as fracao_mitigada_seguro
    from agregado as a
    left join concentracao as c using (cenario, nivel, cultura)
)

select * from final
