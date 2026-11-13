{#
    Dimensão safra. Grão: safra (ano de início), de 1990/91 até a próxima safra.

    fase_enso_safra: fase ENSO (regra NOAA) da estação SON (set-out-nov) do ano de início. É a
    primavera, quando o sinal do ENSO no Sul é mais forte: plantio e estabelecimento das
    culturas de verão e floração e colheita do trigo. Classifica a safra nos cenários da Fase 5.
    A fase no plantio de cada município fica em fct_clima_municipio_safra.
#}
with

safras as (
    select cast(range as integer) as safra_inicio
    from range(1990, extract(year from current_date) + 2)
),

enso as (
    select * from {{ ref('int_enso__fases') }}
),

psr as (
    select min(safra_inicio) as primeira, max(safra_inicio) as ultima
    from {{ ref('int_psr__apolices_escopo') }}
),

credito as (
    select min(safra_inicio) as primeira, max(safra_inicio) as ultima
    from {{ ref('int_mdcr__custeio_escopo') }}
),

final as (
    select
        s.safra_inicio,
        {{ rotulo_safra('s.safra_inicio') }}                as ano_safra,
        son.oni                                             as oni_son,
        coalesce(son.fase_enso, 'nao_observada')            as fase_enso_safra,
        mjj.oni                                             as oni_mjj,
        coalesce(mjj.fase_enso, 'nao_observada')            as fase_enso_mjj,
        s.safra_inicio between 1991 and 2020                as na_normal_climatologica,
        s.safra_inicio between psr.primeira and psr.ultima  as tem_dado_psr,
        s.safra_inicio between credito.primeira and credito.ultima
                                                            as tem_dado_credito
    from safras as s
    cross join psr
    cross join credito
    left join enso as son on son.dt_mes_central = make_date(s.safra_inicio, 10, 1)
    left join enso as mjj on mjj.dt_mes_central = make_date(s.safra_inicio, 6, 1)
)

select * from final
