{# Custeio agregado por UF × produto × mês (recurso CusteioRegiaoUFProduto). Só reconciliação. #}
with

fonte as (
    select * from {{ source('bronze', 'mdcr_custeio_uf_produto') }}
),

final as (
    select
        trim(nomeUF)                                        as uf,
        cast(AnoEmissao as integer)                         as ano_emissao,
        cast(MesEmissao as integer)                         as mes_emissao,
        trim(both '"' from trim(nomeProduto))               as nm_produto,
        trim(Atividade)                                     as cd_atividade,
        trim(cdModalidade)                                  as cd_modalidade,
        trim(cdPrograma)                                    as cd_programa,
        trim(cdSubPrograma)                                 as cd_subprograma,
        trim(cdFonteRecurso)                                as cd_fonte_recurso,
        trim(cdTipoSeguro)                                  as cd_tipo_seguro,
        cast(QtdCusteio as integer)                         as qtd_contratos,
        {{ br_num('VlCusteio') }}                           as vl_custeio,
        {{ br_num('AreaCusteio') }}                         as area_custeio_ha,
        cast(_extracted_at as timestamp)                    as _extracted_at
    from fonte
)

select * from final
