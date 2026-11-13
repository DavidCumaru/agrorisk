{# Municípios do IBGE no escopo. Grão: município (código de 7 dígitos). #}
with

fonte as (
    select * from {{ source('bronze', 'ibge_municipios') }}
),

final as (
    select
        trim(id)                                            as cd_municipio_ibge,
        trim(nome)                                          as nm_municipio,
        trim(uf_sigla)                                      as uf,
        trim(microrregiao_id)                               as cd_microrregiao,
        trim(microrregiao_nome)                             as nm_microrregiao,
        trim(mesorregiao_id)                                as cd_mesorregiao,
        trim(mesorregiao_nome)                              as nm_mesorregiao,
        trim(regiao_imediata_id)                            as cd_regiao_imediata,
        trim(regiao_imediata_nome)                          as nm_regiao_imediata,
        trim(regiao_intermediaria_id)                       as cd_regiao_intermediaria,
        trim(regiao_intermediaria_nome)                     as nm_regiao_intermediaria
    from fonte
)

select * from final
