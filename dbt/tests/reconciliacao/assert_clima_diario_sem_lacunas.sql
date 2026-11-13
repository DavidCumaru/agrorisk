{#
    Completude do clima: todo município tem a série diária contínua (sem dias faltando) e
    todos cobrem o mesmo intervalo. Retorna os municípios fora do padrão.
#}
with

por_municipio as (
    select
        cd_municipio_ibge,
        min(dt)                     as dt_min,
        max(dt)                     as dt_max,
        count(*)                    as dias,
        count(prec_mm)              as dias_com_prec
    from {{ ref('stg_power__clima_diario') }}
    group by all
),

referencia as (
    select mode(dt_min) as dt_min_ref, mode(dt_max) as dt_max_ref from por_municipio
)

select p.*
from por_municipio as p
cross join referencia as r
where p.dias <> datediff('day', p.dt_min, p.dt_max) + 1   -- lacuna na série
   or p.dt_min <> r.dt_min_ref
   or p.dt_max <> r.dt_max_ref
