{#
    Base de modelagem (Fase 4). Grão: município × ciclo × safra, de 2006/07 (início do PSR)
    até a última safra com clima completo, para todos os 1.191 municípios e os 4 ciclos.

    - tem_alvo = true: a célula tem apólices aptas.
    - flag_alvo_maduro = true: além disso, a colheita terminou há 12+ meses do corte do PSR
      (sinistros apurados). SÓ ESTAS entram no treino e na validação.
    - tem_alvo = false: sem seguro naquela safra. Fica na tabela para o scoring da Fase 5
      (o modelo precisa de features onde não há seguro, que é justamente onde está o crédito).

    As features vêm em três blocos, pela informação disponível no momento da decisão:
      [pre]  conhecidas no plantio: histórico de perda (só safras anteriores), produtividade da
             PAM já publicada, ZARC, ONI pré-plantio, atributos do município
      [real] clima realizado na safra (fct_clima_municipio_safra)
      [alvo] taxa de perda, frequência e severidade, e o peso (IS)
    NULLs esperados estão documentados e testados em assert_mart_features_sem_nulos_inesperados.
#}
with

clima as (
    select * from {{ ref('fct_clima_municipio_safra') }}
    where flag_ciclo_completo and safra_inicio >= 2006
),

municipio as (
    select * from {{ ref('dim_municipio') }}
),

safra as (
    select * from {{ ref('dim_safra') }}
),

alvo as (
    select
        cd_municipio_ibge, ciclo, safra_inicio,
        count(*)                                                        as apolices,
        sum(vl_importancia_segurada)                                    as is_total,
        sum(vl_importancia_segurada_real)                               as is_total_real,
        sum(vl_indenizacao)                                             as indenizacao,
        sum(vl_indenizacao_real)                                        as indenizacao_real,
        sum(flag_sinistro_indenizado::int)                              as apolices_indenizadas,
        sum(vl_indenizacao) filter (where flag_sinistro_indenizado)     as indenizacao_sinistradas,
        sum(vl_importancia_segurada) filter (where flag_sinistro_indenizado)
                                                                        as is_sinistradas,
        sum(area_segurada_ha)                                           as area_segurada_ha
    from {{ ref('fct_apolice_psr') }}
    where flag_apto_alvo
    group by all
),

historico as (
    select * from {{ ref('int_psr__historico_safra') }}
),

corte_psr as (
    -- data de corte da base do PSR: a última apólice emitida no arquivo mais recente
    select max(dt_apolice) as dt_corte from {{ ref('fct_apolice_psr') }}
),

pam as (
    select * from {{ ref('int_pam__estrutura_safra') }}
),

final as (
    select
        -- chaves e atributos
        c.cd_municipio_ibge,
        c.ciclo,
        c.cultura,
        c.safra_inicio,
        c.ano_safra,
        m.uf,
        m.cd_mesorregiao,
        m.nm_mesorregiao,
        m.bioma,
        m.celula_clima_id,

        -- [alvo]
        a.apolices is not null                                          as tem_alvo,
        -- maturidade dos sinistros (IBNR): só conta como alvo se a colheita terminou ao menos
        -- 12 meses antes do corte da base; antes disso, indenizações podem não ter sido pagas
        c.dt_fim_ciclo,
        cp.dt_corte                                                     as dt_corte_psr,
        a.apolices is not null
            and c.dt_fim_ciclo + interval 365 day <= cp.dt_corte        as flag_alvo_maduro,
        coalesce(a.apolices, 0)                                         as apolices,
        a.is_total,
        a.is_total_real,
        a.indenizacao,
        a.indenizacao_real,
        a.indenizacao / nullif(a.is_total, 0)                           as taxa_perda,
        a.apolices_indenizadas / a.apolices                             as frequencia,
        coalesce(a.indenizacao_sinistradas / nullif(a.is_sinistradas, 0), 0)
                                                                        as severidade,

        -- [pre] estrutura e histórico
        m.area_km2_aprox,
        c.zarc_decendios_risco20,
        c.origem_plantio,
        c.oni_pre_plantio,
        c.fase_enso_pre_plantio,
        h.hist_mun_taxa_perda,
        h.hist_mun_frequencia,
        h.hist_mun_is,
        h.hist_mun_apolices,
        h.hist_mun_safras_com_apolice,
        h.hist_meso_taxa_perda,
        h.hist_uf_taxa_perda,
        h.area_segurada_safra_anterior_ha,
        h.area_segurada_safra_anterior_ha / nullif(p.area_plantada_ultimo_ano_ha, 0)
                                                                        as penetracao_seguro_area,
        p.ultimo_ano_pam,
        p.pam_anos_com_producao,
        p.rend_media_10a_kg_ha,
        p.rend_tendencia_kg_ha_ano,
        p.rend_cv_residual_10a,
        p.rend_ultimo_ano_kg_ha,
        coalesce(p.area_plantada_ultimo_ano_ha, 0)                      as area_plantada_ultimo_ano_ha,

        -- [real] clima da safra
        s.fase_enso_safra,
        c.oni_trimestre_plantio,
        c.fase_enso_plantio,
        c.prec_ciclo_mm,
        c.prec_ciclo_anomalia_pct,
        c.prec_estabelecimento_mm,
        c.prec_reprodutivo_mm,
        c.prec_reprodutivo_anomalia_pct,
        c.prec_colheita_mm,
        c.prec_colheita_anomalia_pct,
        c.dias_chuva_forte_colheita,
        c.max_dias_secos_ciclo,
        c.max_dias_secos_reprodutivo,
        c.dias_tmax32_florescimento,
        c.tmax_media_florescimento,
        c.dias_geada_reprodutivo,
        c.dias_geada_ciclo,
        c.tmin_minima_ciclo,
        c.rad_media_ciclo_mj_m2,
        c.spi1_florescimento,
        c.spi3_fim_enchimento
    from clima as c
    inner join municipio as m using (cd_municipio_ibge)
    inner join safra as s using (safra_inicio)
    left join alvo as a using (cd_municipio_ibge, ciclo, safra_inicio)
    left join historico as h using (cd_municipio_ibge, ciclo, safra_inicio)
    left join pam as p using (cd_municipio_ibge, ciclo, safra_inicio)
    cross join corte_psr as cp
)

select * from final
