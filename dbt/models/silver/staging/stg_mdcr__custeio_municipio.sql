{#
    Custeio por município × produto × mês, tipado. Grão: as 14 dimensões da fonte
    (verificado: identificam a linha). Todas as atividades e produtos; o recorte fica em
    int_mdcr__custeio_escopo.
#}
with

fonte as (
    select * from {{ source('bronze', 'mdcr_custeio_municipio_produto') }}
),

uf as (
    select * from {{ ref('seed_uf') }}
),

tipado as (
    select
        trim(codIbge)                                       as cd_municipio_ibge,
        trim(Municipio)                                     as nm_municipio_fonte,
        trim(codCadMu)                                      as cd_municipio_bcb,
        trim(cdEstado)                                      as cd_estado_bcb,
        cast(AnoEmissao as integer)                         as ano_emissao,
        cast(MesEmissao as integer)                         as mes_emissao,
        make_date(cast(AnoEmissao as integer), cast(MesEmissao as integer), 1)
                                                            as dt_mes_emissao,
        trim(cdProduto)                                     as cd_produto,
        trim(both '"' from trim(nomeProduto))               as nm_produto,
        trim(Atividade)                                     as cd_atividade,
        trim(cdModalidade)                                  as cd_modalidade,
        trim(cdPrograma)                                    as cd_programa,
        trim(cdSubPrograma)                                 as cd_subprograma,
        trim(cdFonteRecurso)                                as cd_fonte_recurso,
        trim(cdTipoSeguro)                                  as cd_tipo_seguro,
        {{ br_num('VlCusteio') }}                           as vl_custeio,
        {{ br_num('AreaCusteio') }}                         as area_custeio_ha,
        _file_sha256,
        cast(_extracted_at as timestamp)                    as _extracted_at
    from fonte
),

final as (
    select
        md5(concat_ws('|', t.cd_municipio_ibge, t.nm_municipio_fonte, t.cd_municipio_bcb,
                      t.cd_estado_bcb, t.ano_emissao, t.mes_emissao, t.cd_produto, t.nm_produto,
                      t.cd_atividade, t.cd_modalidade, t.cd_programa, t.cd_subprograma,
                      t.cd_fonte_recurso, t.cd_tipo_seguro))  as id_linha,
        uf.uf,
        t.*
    from tipado as t
    left join uf on left(t.cd_municipio_ibge, 2) = uf.uf_codigo_ibge
)

select * from final
