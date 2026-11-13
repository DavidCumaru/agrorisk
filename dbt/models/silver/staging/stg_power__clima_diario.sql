{#
    Clima diário por município (NASA POWER no ponto representativo). Grão: município × dia.
    -999 (ausente na fonte) vira NULL. Unidades: °C, mm/dia, MJ/m²/dia, %.
#}
with

fonte as (
    select * from {{ source('bronze', 'clima_power_diario') }}
),

tipado as (
    select
        cast(cd_municipio as varchar)                                   as cd_municipio_ibge,
        uf,
        cast(make_date(cast(YEAR as integer), 1, 1)
             + (cast(DOY as integer) - 1) * interval 1 day as date)    as dt,
        cast(nullif(T2M_MAX, '-999') as double)                         as tmax_c,
        cast(nullif(T2M_MIN, '-999') as double)                         as tmin_c,
        cast(nullif(T2M, '-999') as double)                             as tmed_c,
        cast(nullif(PRECTOTCORR, '-999') as double)                     as prec_mm,
        cast(nullif(ALLSKY_SFC_SW_DWN, '-999') as double)               as rad_mj_m2,
        cast(nullif(RH2M, '-999') as double)                            as ur_pct,
        cast(elevacao_merra2_m as double)                               as elevacao_merra2_m,
        cast(_extracted_at as timestamp)                                as _extracted_at
    from fonte
)

select * from tipado
