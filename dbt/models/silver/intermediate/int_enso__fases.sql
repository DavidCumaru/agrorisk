{#
    Fase ENSO de cada estação pela regra operacional da NOAA: El Niño (La Niña) quando o ONI
    fica >= +0,5 (<= -0,5) por pelo menos 5 estações sobrepostas consecutivas.
    Grão: estação (mês central). Técnica: gaps-and-islands sobre a sequência de estações.
#}
with

oni as (
    select
        *,
        row_number() over (order by dt_mes_central)            as seq,
        case when oni >= 0.5 then 'quente'
             when oni <= -0.5 then 'frio'
             else 'neutro' end                                  as sinal
    from {{ ref('stg_noaa__oni') }}
),

ilhas as (
    select
        *,
        seq - row_number() over (partition by sinal order by seq) as ilha
    from oni
),

duracao as (
    select
        *,
        count(*) over (partition by sinal, ilha)                as estacoes_seguidas
    from ilhas
),

final as (
    select
        dt_mes_central,
        estacao,
        ano,
        mes_central,
        oni,
        estacoes_seguidas,
        case
            when sinal = 'quente' and estacoes_seguidas >= 5 then 'el_nino'
            when sinal = 'frio' and estacoes_seguidas >= 5 then 'la_nina'
            else 'neutro'
        end                                                     as fase_enso
    from duracao
)

select * from final
