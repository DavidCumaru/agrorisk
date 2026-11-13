{#
    Fato apólice do PSR no escopo do MVP. Grão: apólice (id_proposta).
    Chaves: dim_municipio (cd_municipio_ibge), dim_cultura (ciclo), dim_safra (safra_inicio).
    Valores nominais e reais (R$ do mês-base do IPCA). Inclui as apólices fora do alvo
    (flag_apto_alvo = false) para manter a reconciliação com a Silver; o alvo filtra.
#}
with

apolices as (
    select * from {{ ref('int_psr__apolices_escopo') }}
),

final as (
    select
        id_proposta,
        cd_municipio_ibge,
        ciclo,
        safra_inicio,
        uf,
        cultura,
        seguradora,
        tipo_seguro,
        dt_proposta,
        dt_apolice,
        dt_inicio_vigencia,
        dt_fim_vigencia,
        area_segurada                       as area_segurada_ha,
        produtividade_estimada,
        produtividade_segurada,
        nivel_cobertura,
        taxa_premio,
        vl_importancia_segurada,
        vl_premio_liquido,
        vl_subvencao_federal,
        vl_indenizacao,
        vl_importancia_segurada_real,
        vl_premio_liquido_real,
        vl_subvencao_federal_real,
        vl_indenizacao_real,
        status_sinistro,
        evento_preponderante,
        flag_sinistro_indenizado,
        flag_apto_alvo,
        flag_geocodigo_invalido,
        flag_indenizacao_maior_que_is,
        flag_nivel_cobertura_invalido,
        segurado_hash
    from apolices
)

select * from final
