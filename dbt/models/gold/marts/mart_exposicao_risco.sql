{#
    Base de BI (Power BI, Qlik, Streamlit). Grão: município × cultura × safra.
    Junta a exposição de crédito (MDCR) com o seguro (PSR) e os atributos do município já
    desnormalizados, porque ferramentas de BI preferem uma tabela larga.
    Milho fica no nível cultura (1ª + 2ª safra), porque o crédito não separa os ciclos.
    A perda esperada por cenário entra na Fase 5 (fct_score_risco).
    Contrato de dados (tipos) aplicado: mudar uma coluna quebra o build, não o dashboard.
#}
with

credito as (
    select
        cd_municipio_ibge, cultura, safra_inicio,
        sum(vl_custeio_real)                                as custeio_real,
        sum(area_custeio_ha)                                as area_custeio_ha
    from {{ ref('fct_credito_custeio') }}
    group by all
),

seguro as (
    select
        cd_municipio_ibge, cultura, safra_inicio,
        count(*)                                            as apolices,
        sum(area_segurada_ha)                               as area_segurada_ha,
        sum(vl_importancia_segurada_real)                   as is_real,
        sum(vl_premio_liquido_real)                         as premio_real,
        sum(vl_subvencao_federal_real)                      as subvencao_real,
        sum(vl_indenizacao_real)                            as indenizacao_real,
        sum(vl_indenizacao)                                 as indenizacao_nominal,
        sum(vl_importancia_segurada)                        as is_nominal
    from {{ ref('fct_apolice_psr') }}
    where flag_apto_alvo
    group by all
),

chaves as (
    select cd_municipio_ibge, cultura, safra_inicio from credito
    union
    select cd_municipio_ibge, cultura, safra_inicio from seguro
),

final as (
    select
        k.cd_municipio_ibge,
        m.nm_municipio,
        m.uf,
        m.nm_mesorregiao,
        m.bioma,
        m.ponto_lat,
        m.ponto_lon,
        k.cultura,
        k.safra_inicio,
        s.ano_safra,
        s.fase_enso_safra,
        coalesce(c.custeio_real, 0)                         as custeio_real,
        coalesce(c.area_custeio_ha, 0)                      as area_custeio_ha,
        coalesce(g.apolices, 0)                             as apolices,
        coalesce(g.area_segurada_ha, 0)                     as area_segurada_ha,
        coalesce(g.is_real, 0)                              as is_real,
        coalesce(g.premio_real, 0)                          as premio_real,
        coalesce(g.subvencao_real, 0)                       as subvencao_real,
        coalesce(g.indenizacao_real, 0)                     as indenizacao_real,
        g.indenizacao_nominal / nullif(g.is_nominal, 0)     as taxa_perda_observada,
        g.indenizacao_real / nullif(g.premio_real, 0)       as sinistralidade,
        g.is_real / nullif(c.custeio_real, 0)               as razao_is_custeio,
        c.custeio_real is not null                          as tem_credito,
        g.apolices is not null                              as tem_seguro
    from chaves as k
    inner join {{ ref('dim_municipio') }} as m using (cd_municipio_ibge)
    inner join {{ ref('dim_safra') }} as s using (safra_inicio)
    left join credito as c using (cd_municipio_ibge, cultura, safra_inicio)
    left join seguro as g using (cd_municipio_ibge, cultura, safra_inicio)
)

select * from final
