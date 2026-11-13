{#
    Clima de cada safra por município e ciclo, agregado por janela fenológica.
    Grão: município × ciclo × safra (safra_inicio).

    Duas famílias de variáveis, com usos diferentes (ver docs/adr/0008):
    - conhecidas ANTES do plantio (modelo pré-safra): oni_pre_plantio, fase_enso_pre_plantio,
      zarc_decendios_risco20;
    - clima REALIZADO na safra (modelo com clima observado e cenários): todas as demais.

    Anomalias: em relação à climatologia 1991-2020 do próprio município × ciclo, calculada só
    com safras de janela completa. Safras em andamento ficam com flag_ciclo_completo = false.
#}
with

janelas as (
    select * from {{ ref('int_fenologia__janelas') }}
),

diario as (
    select * from {{ ref('stg_power__clima_diario') }}
),

spi as (
    select * from {{ ref('int_clima__spi_mensal') }}
),

enso as (
    select * from {{ ref('int_enso__fases') }}
),

ciclo as (
    select
        cd_municipio_ibge, uf, ciclo, cultura, safra_inicio, dt_plantio, origem_plantio,
        zarc_decendios_risco20,
        min(dt_inicio)                                                  as dt_inicio_ciclo,
        max(dt_fim_exclusivo)                                           as dt_fim_ciclo,
        sum(dias_fase)                                                  as dias_esperados,
        min(dt_inicio) filter (where fase = 'florescimento')            as dt_inicio_florescimento,
        max(dt_fim_exclusivo) filter (where fase = 'florescimento')     as dt_fim_florescimento,
        max(dt_fim_exclusivo) filter (where fase = 'enchimento')        as dt_fim_enchimento
    from janelas
    group by all
),

dias as (
    -- cada dia do ciclo, com a fase a que pertence
    select
        j.cd_municipio_ibge, j.ciclo, j.safra_inicio, j.fase,
        d.dt, d.prec_mm, d.tmax_c, d.tmin_c, d.rad_mj_m2
    from janelas as j
    inner join diario as d
        on d.cd_municipio_ibge = j.cd_municipio_ibge
       and d.dt >= j.dt_inicio
       and d.dt < j.dt_fim_exclusivo
),

ilhas_secas as (
    -- sequências de dias secos (< 1 mm): gaps-and-islands no ciclo e no período reprodutivo
    select
        *,
        prec_mm < 1                                                     as seco,
        fase in ('florescimento', 'enchimento')                        as reprodutivo,
        row_number() over (partition by cd_municipio_ibge, ciclo, safra_inicio order by dt)
        - row_number() over (partition by cd_municipio_ibge, ciclo, safra_inicio, prec_mm < 1
                             order by dt)                               as ilha_ciclo,
        row_number() over (partition by cd_municipio_ibge, ciclo, safra_inicio,
                                        fase in ('florescimento', 'enchimento') order by dt)
        - row_number() over (partition by cd_municipio_ibge, ciclo, safra_inicio,
                                          fase in ('florescimento', 'enchimento'), prec_mm < 1
                             order by dt)                               as ilha_reprodutiva
    from dias
),

secas as (
    select
        cd_municipio_ibge, ciclo, safra_inicio,
        max(n_ciclo)                                                    as max_dias_secos_ciclo,
        max(n_reprodutivo)                                              as max_dias_secos_reprodutivo
    from (
        select
            cd_municipio_ibge, ciclo, safra_inicio,
            count(*) over (partition by cd_municipio_ibge, ciclo, safra_inicio, ilha_ciclo)
                                                                        as n_ciclo,
            case when reprodutivo then count(*) over (
                partition by cd_municipio_ibge, ciclo, safra_inicio, reprodutivo, ilha_reprodutiva)
            end                                                         as n_reprodutivo
        from ilhas_secas
        where seco
    )
    group by all
),

agregados as (
    select
        cd_municipio_ibge, ciclo, safra_inicio,
        count(prec_mm)                                                  as dias_observados,
        sum(prec_mm)                                                    as prec_ciclo_mm,
        sum(prec_mm) filter (where fase = 'estabelecimento')            as prec_estabelecimento_mm,
        sum(prec_mm) filter (where fase in ('florescimento', 'enchimento'))
                                                                        as prec_reprodutivo_mm,
        sum(prec_mm) filter (where fase = 'colheita')                   as prec_colheita_mm,
        count(*) filter (where fase = 'colheita' and prec_mm >= 20)     as dias_chuva_forte_colheita,
        count(*) filter (where fase = 'florescimento' and tmax_c > 32)  as dias_tmax32_florescimento,
        avg(tmax_c) filter (where fase = 'florescimento')               as tmax_media_florescimento,
        count(*) filter (where fase in ('florescimento', 'enchimento') and tmin_c <= 2)
                                                                        as dias_geada_reprodutivo,
        count(*) filter (where tmin_c <= 2)                             as dias_geada_ciclo,
        min(tmin_c)                                                     as tmin_minima_ciclo,
        avg(rad_mj_m2)                                                  as rad_media_ciclo_mj_m2
    from dias
    group by all
),

base as (
    select
        c.*,
        coalesce(a.dias_observados, 0)                                  as dias_observados,
        coalesce(a.dias_observados, 0) = c.dias_esperados               as flag_ciclo_completo,
        a.prec_ciclo_mm, a.prec_estabelecimento_mm, a.prec_reprodutivo_mm, a.prec_colheita_mm,
        a.dias_chuva_forte_colheita, a.dias_tmax32_florescimento, a.tmax_media_florescimento,
        a.dias_geada_reprodutivo, a.dias_geada_ciclo, a.tmin_minima_ciclo, a.rad_media_ciclo_mj_m2,
        coalesce(s.max_dias_secos_ciclo, 0)                             as max_dias_secos_ciclo,
        coalesce(s.max_dias_secos_reprodutivo, 0)                       as max_dias_secos_reprodutivo
    from ciclo as c
    left join agregados as a using (cd_municipio_ibge, ciclo, safra_inicio)
    left join secas as s using (cd_municipio_ibge, ciclo, safra_inicio)
),

climatologia as (
    select
        cd_municipio_ibge, ciclo,
        avg(prec_ciclo_mm)                                              as prec_ciclo_clim_mm,
        avg(prec_reprodutivo_mm)                                        as prec_reprodutivo_clim_mm,
        avg(prec_colheita_mm)                                           as prec_colheita_clim_mm,
        count(*)                                                        as safras_na_climatologia
    from base
    where flag_ciclo_completo and safra_inicio between 1991 and 2020
    group by all
),

final as (
    select
        b.cd_municipio_ibge,
        b.uf,
        b.ciclo,
        b.cultura,
        b.safra_inicio,
        {{ rotulo_safra('b.safra_inicio') }}                            as ano_safra,
        b.dt_plantio,
        b.origem_plantio,
        b.dt_inicio_ciclo,
        b.dt_fim_ciclo,
        b.dias_esperados,
        b.dias_observados,
        b.flag_ciclo_completo,

        -- conhecidas antes do plantio
        b.zarc_decendios_risco20,
        pre.oni                                                         as oni_pre_plantio,
        pre.fase_enso                                                   as fase_enso_pre_plantio,

        -- clima realizado
        tri.oni                                                         as oni_trimestre_plantio,
        tri.fase_enso                                                   as fase_enso_plantio,
        b.prec_ciclo_mm,
        k.prec_ciclo_clim_mm,
        100 * (b.prec_ciclo_mm / nullif(k.prec_ciclo_clim_mm, 0) - 1)   as prec_ciclo_anomalia_pct,
        b.prec_estabelecimento_mm,
        b.prec_reprodutivo_mm,
        100 * (b.prec_reprodutivo_mm / nullif(k.prec_reprodutivo_clim_mm, 0) - 1)
                                                                        as prec_reprodutivo_anomalia_pct,
        b.prec_colheita_mm,
        100 * (b.prec_colheita_mm / nullif(k.prec_colheita_clim_mm, 0) - 1)
                                                                        as prec_colheita_anomalia_pct,
        b.dias_chuva_forte_colheita,
        b.max_dias_secos_ciclo,
        b.max_dias_secos_reprodutivo,
        b.dias_tmax32_florescimento,
        b.tmax_media_florescimento,
        b.dias_geada_reprodutivo,
        b.dias_geada_ciclo,
        b.tmin_minima_ciclo,
        b.rad_media_ciclo_mj_m2,
        s1.spi_1m                                                       as spi1_florescimento,
        s3.spi_3m                                                       as spi3_fim_enchimento,
        k.safras_na_climatologia
    from base as b
    left join climatologia as k using (cd_municipio_ibge, ciclo)
    left join enso as tri
        on tri.dt_mes_central = cast(date_trunc('month', b.dt_plantio) as date)
    -- estação centrada 2 meses antes do plantio: termina no mês anterior, já publicada
    left join enso as pre
        on pre.dt_mes_central = cast(date_trunc('month', b.dt_plantio) - interval 2 month as date)
    left join spi as s1
        on s1.cd_municipio_ibge = b.cd_municipio_ibge
       and s1.dt_mes = cast(date_trunc('month', b.dt_inicio_florescimento
                                       + cast(datediff('day', b.dt_inicio_florescimento,
                                                       b.dt_fim_florescimento) // 2 as integer))
                            as date)
    left join spi as s3
        on s3.cd_municipio_ibge = b.cd_municipio_ibge
       and s3.dt_mes = cast(date_trunc('month', b.dt_fim_enchimento - interval 1 day) as date)
    where b.dias_observados > 0  -- safras ainda sem nenhum dia observado ficam de fora
)

select * from final
