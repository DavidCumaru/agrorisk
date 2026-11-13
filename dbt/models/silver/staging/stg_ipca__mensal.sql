{#
    IPCA mensal com número-índice encadeado e fator para trazer valores ao mês-base.
    valor_real = valor_nominal × fator_para_base, com o valor nominal datado no mês dele.
    Mês-base: var('ipca_mes_base'), fixo para os números do portfólio não mudarem a cada carga.
#}
with

fonte as (
    select * from {{ source('bronze', 'ipca_sgs_433') }}
),

tipado as (
    select
        cast(strptime(data, '%d/%m/%Y') as date)            as dt_mes,
        cast(valor as double)                               as variacao_pct  -- decimal com ponto
    from fonte
),

indice as (
    select
        dt_mes,
        variacao_pct,
        exp(sum(ln(1 + variacao_pct / 100)) over (order by dt_mes
            rows between unbounded preceding and current row)) as indice
    from tipado
),

base as (
    select indice as indice_base
    from indice
    where dt_mes = cast('{{ var("ipca_mes_base") }}' as date)
),

final as (
    select
        i.dt_mes,
        i.variacao_pct,
        i.indice,
        b.indice_base / i.indice                            as fator_para_base,
        cast('{{ var("ipca_mes_base") }}' as date)          as dt_mes_base
    from indice as i
    cross join base as b
)

select * from final
