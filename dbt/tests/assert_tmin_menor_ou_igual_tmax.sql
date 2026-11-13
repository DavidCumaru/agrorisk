{# Coerência física: Tmin <= Tmed <= Tmax em todo dia com dado (tolerância de 0,05 °C). #}
select cd_municipio_ibge, dt, tmin_c, tmed_c, tmax_c
from {{ ref('stg_power__clima_diario') }}
where tmin_c > tmax_c + 0.05
   or tmed_c < tmin_c - 0.05
   or tmed_c > tmax_c + 0.05
