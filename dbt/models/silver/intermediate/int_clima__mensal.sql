{#
    Precipitação mensal por município (base do SPI). Grão: município × mês.
    prec_mm fica NULL em meses incompletos (mês corrente ou dias ausentes), para o SPI não
    tratar um mês parcial como mês seco.
#}
with

diario as (
    select * from {{ ref('stg_power__clima_diario') }}
),

mensal as (
    select
        cd_municipio_ibge,
        cast(date_trunc('month', dt) as date)               as dt_mes,
        count(prec_mm)                                      as dias_com_dado,
        sum(prec_mm)                                        as prec_soma_mm
    from diario
    group by all
),

final as (
    select
        cd_municipio_ibge,
        dt_mes,
        dias_com_dado,
        extract(day from last_day(dt_mes))                  as dias_no_mes,
        case when dias_com_dado = extract(day from last_day(dt_mes))
             then prec_soma_mm end                          as prec_mm
    from mensal
)

select * from final
