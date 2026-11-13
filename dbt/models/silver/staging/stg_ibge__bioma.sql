{# Bioma predominante (maior área) por município, IBGE 2024 sobre o mapa 1:250.000 de 2019. #}
with

fonte as (
    select * from {{ source('bronze', 'ibge_bioma') }}
),

final as (
    select
        trim("Geocódigo")               as cd_municipio_ibge,
        trim("Sigla da UF")             as uf,
        trim("Bioma predominante")      as bioma
    from fonte
)

select * from final
