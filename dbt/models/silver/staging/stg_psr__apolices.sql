{#
    PSR tipado e deduplicado. Grão: uma linha por apólice (id_proposta).
    Mantém todas as UFs e culturas; o recorte do MVP fica em int_psr__apolices_escopo.
    Nada é descartado por qualidade aqui: problemas viram flags testáveis.
#}
with

fonte as (
    select * from {{ source('bronze', 'psr_apolices') }}
),

uf as (
    select * from {{ ref('seed_uf') }}
),

tipado as (
    select
        cast(ID_PROPOSTA as bigint)                         as id_proposta,
        trim(NR_PROPOSTA)                                   as nr_proposta,
        trim(NR_APOLICE)                                    as nr_apolice,
        trim(NM_RAZAO_SOCIAL)                               as seguradora,
        trim(CD_PROCESSO_SUSEP)                             as cd_processo_susep,

        {{ br_date('DT_PROPOSTA') }}                        as dt_proposta,
        {{ br_date('DT_APOLICE') }}                         as dt_apolice,
        cast(ANO_APOLICE as integer)                        as ano_apolice,
        -- 22-23/07/2016 é data de carga, não de vigência (100% de 2006-2015; docs/fontes.md)
        DT_INICIO_VIGENCIA in ('22/07/2016', '23/07/2016')  as flag_vigencia_placeholder,
        case when DT_INICIO_VIGENCIA not in ('22/07/2016', '23/07/2016')
             then {{ br_date('DT_INICIO_VIGENCIA') }} end   as dt_inicio_vigencia,
        case when DT_INICIO_VIGENCIA not in ('22/07/2016', '23/07/2016')
             then {{ br_date('DT_FIM_VIGENCIA') }} end      as dt_fim_vigencia,

        upper(trim(SG_UF_PROPRIEDADE))                      as uf,
        case when regexp_full_match(trim(CD_GEOCMU), '\d{7}')
             then trim(CD_GEOCMU) end                       as cd_municipio_ibge,
        trim(NM_MUNICIPIO_PROPRIEDADE)                      as nm_municipio_fonte,
        {{ br_num('NR_DECIMAL_LATITUDE_2CASAS') }}          as latitude_2casas,
        {{ br_num('NR_DECIMAL_LONGITUDE_2CASAS') }}         as longitude_2casas,

        trim(NM_CULTURA_GLOBAL)                             as cultura_fonte,
        nullif(trim(NM_CLASSIF_PRODUTO), '-')               as tipo_seguro,
        {{ br_num('NR_AREA_TOTAL') }}                       as area_segurada,
        {{ br_num('NR_ANIMAL') }}                           as nr_animais,
        {{ br_num('NR_PRODUTIVIDADE_ESTIMADA') }}           as produtividade_estimada,
        {{ br_num('NR_PRODUTIVIDADE_SEGURADA') }}           as produtividade_segurada,
        -- fora de (0, 1] não há padrão (900, 200, 1.43...): vira NULL + flag, sem "corrigir"
        case when {{ br_num('NivelDeCobertura') }} > 0 and {{ br_num('NivelDeCobertura') }} <= 1
             then {{ br_num('NivelDeCobertura') }} end      as nivel_cobertura,
        coalesce(not ({{ br_num('NivelDeCobertura') }} > 0
                      and {{ br_num('NivelDeCobertura') }} <= 1), false)
                                                            as flag_nivel_cobertura_invalido,

        {{ br_num('VL_LIMITE_GARANTIA') }}                  as vl_importancia_segurada,
        {{ br_num('VL_PREMIO_LIQUIDO') }}                   as vl_premio_liquido,
        {{ br_num('PE_TAXA') }}                             as taxa_premio,
        {{ br_num('VL_SUBVENCAO_FEDERAL') }}                as vl_subvencao_federal,
        -- '-' = sem aviso de sinistro => indenização zero (o status abaixo guarda a diferença)
        coalesce({{ br_num('"VALOR_INDENIZAÇÃO"') }}, 0)    as vl_indenizacao,
        nullif(trim(EVENTO_PREPONDERANTE), '-')             as evento_preponderante,

        NR_DOCUMENTO_SEGURADO_HASH                          as segurado_hash,

        periodo                                             as _particao,
        _source_row,
        _file_sha256,
        cast(_extracted_at as timestamp)                    as _extracted_at
    from fonte
),

deduplicado as (
    -- 1 duplicata exata conhecida (id_proposta 1956479). Regra geral: fica a extração mais
    -- recente; empate -> partição mais recente -> primeira linha do arquivo.
    select *
    from tipado
    qualify row_number() over (
        partition by id_proposta
        order by _extracted_at desc, _particao desc, _source_row
    ) = 1
),

final as (
    select
        d.*,
        case
            when d.vl_indenizacao > 0 then 'indenizado'
            when d.evento_preponderante is not null then 'avisado_sem_indenizacao'
            else 'sem_aviso'
        end                                                  as status_sinistro,
        d.vl_indenizacao > 0                                 as flag_sinistro_indenizado,
        d.cd_municipio_ibge is null                          as flag_geocodigo_invalido,
        coalesce(left(d.cd_municipio_ibge, 2) <> uf.uf_codigo_ibge, false)
            and uf.uf is not null                            as flag_geocodigo_fora_da_uf,
        coalesce(d.vl_importancia_segurada, 0) <= 0          as flag_is_nao_positiva,
        d.vl_indenizacao > d.vl_importancia_segurada         as flag_indenizacao_maior_que_is
    from deduplicado as d
    left join uf on d.uf = uf.uf
)

select * from final
