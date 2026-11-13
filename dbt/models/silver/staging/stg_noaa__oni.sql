{#
    ONI por estação (trimestre móvel). Grão: estação. O mês central define a data da estação:
    DJF de 1951 = dez/1950 + jan + fev/1951, centrado em jan/1951; NDJ de 1950 centrado em dez/1950.
#}
with

fonte as (
    select * from {{ source('bronze', 'enso_oni') }}
),

estacoes as (
    select * from (values
        ('DJF', 1), ('JFM', 2), ('FMA', 3), ('MAM', 4), ('AMJ', 5), ('MJJ', 6),
        ('JJA', 7), ('JAS', 8), ('ASO', 9), ('SON', 10), ('OND', 11), ('NDJ', 12)
    ) as t(estacao, mes_central)
),

final as (
    select
        f.SEAS                                                  as estacao,
        cast(f.YR as integer)                                   as ano,
        e.mes_central,
        make_date(cast(f.YR as integer), e.mes_central, 1)      as dt_mes_central,
        cast(f.TOTAL as double)                                 as tsm_nino34_c,
        cast(f.ANOM as double)                                  as oni
    from fonte as f
    inner join estacoes as e on f.SEAS = e.estacao
)

select * from final
