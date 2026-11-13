{#
    Fato crédito de custeio. Grão: município × cultura × mês de emissão (como no brief).
    Agrega as dimensões administrativas da MDCR (programa, fonte de recurso, modalidade, tipo
    de seguro), cujos códigos ainda não têm tabela de domínio oficial (docs/fontes.md).
    Milho entra como ciclo 'milho_sem_ciclo': a fonte não separa 1ª e 2ª safra.
#}
with

custeio as (
    select * from {{ ref('int_mdcr__custeio_escopo') }}
),

final as (
    select
        cd_municipio_ibge,
        cultura,
        any_value(ciclo)                    as ciclo,
        dt_mes_emissao,
        any_value(uf)                       as uf,
        any_value(safra_inicio)             as safra_inicio,  -- determinado por cultura + mês
        sum(vl_custeio)                     as vl_custeio,
        sum(vl_custeio_real)                as vl_custeio_real,
        sum(area_custeio_ha)                as area_custeio_ha,
        count(*)                            as linhas_fonte
    from custeio
    group by cd_municipio_ibge, cultura, dt_mes_emissao
)

select * from final
