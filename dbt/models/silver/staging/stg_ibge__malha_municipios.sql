{# Ponto de consulta do clima e área aproximada por município. Grão: município. #}
with

fonte as (
    select * from {{ source('bronze', 'ibge_malha_municipios') }}
),

final as (
    select
        trim(codarea)                       as cd_municipio_ibge,
        uf,
        cast(ponto_lat as double)           as ponto_lat,
        cast(ponto_lon as double)           as ponto_lon,
        metodo_ponto,
        cast(area_km2_aprox as double)      as area_km2_aprox
    from fonte
)

select * from final
