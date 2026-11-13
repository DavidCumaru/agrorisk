{#
    Histórico de sinistralidade conhecido antes da safra, por município × ciclo × safra.
    Usa só safras ANTERIORES (s < t): a perda da safra anterior já está apurada no plantio
    seguinte. Três níveis (município, mesorregião, UF), porque municípios com pouco histórico
    precisam de uma referência regional (base para credibilidade/shrinkage na Fase 4).
    É também o baseline da Fase 4: a média histórica de taxa de perda por município × cultura.
#}
with

apolices as (
    select a.*, m.cd_mesorregiao
    from {{ ref('int_psr__apolices_escopo') }} as a
    inner join {{ ref('stg_ibge__municipios') }} as m using (cd_municipio_ibge)
    where a.flag_apto_alvo
),

grade as (
    select m.cd_municipio_ibge, m.cd_mesorregiao, m.uf, c.ciclo, s.safra_inicio
    from {{ ref('stg_ibge__municipios') }} as m
    cross join (select ciclo from {{ ref('seed_ciclo') }}) as c
    cross join (select cast(range as integer) as safra_inicio from range(2006, extract(year from current_date) + 1)) as s
),

por_municipio as (
    select cd_municipio_ibge, ciclo, safra_inicio,
           sum(vl_indenizacao) as ind, sum(vl_importancia_segurada) as is_total,
           count(*) as apolices, sum(flag_sinistro_indenizado::int) as indenizadas,
           sum(area_segurada) as area_segurada
    from apolices group by all
),

por_meso as (
    select cd_mesorregiao, ciclo, safra_inicio,
           sum(vl_indenizacao) as ind, sum(vl_importancia_segurada) as is_total
    from apolices group by all
),

por_uf as (
    select uf, ciclo, safra_inicio,
           sum(vl_indenizacao) as ind, sum(vl_importancia_segurada) as is_total
    from apolices group by all
),

base as (
    select
        g.*,
        coalesce(m.ind, 0) as ind_m, coalesce(m.is_total, 0) as is_m,
        coalesce(m.apolices, 0) as apol_m, coalesce(m.indenizadas, 0) as indz_m,
        coalesce(m.area_segurada, 0) as area_m,
        coalesce(r.ind, 0) as ind_r, coalesce(r.is_total, 0) as is_r,
        coalesce(u.ind, 0) as ind_u, coalesce(u.is_total, 0) as is_u
    from grade as g
    left join por_municipio as m using (cd_municipio_ibge, ciclo, safra_inicio)
    left join por_meso as r on r.cd_mesorregiao = g.cd_mesorregiao and r.ciclo = g.ciclo and r.safra_inicio = g.safra_inicio
    left join por_uf as u on u.uf = g.uf and u.ciclo = g.ciclo and u.safra_inicio = g.safra_inicio
),

acumulado as (
    -- janela "todas as safras anteriores": rows between unbounded preceding and 1 preceding
    select
        cd_municipio_ibge, ciclo, safra_inicio,
        sum(ind_m) over w_m                                 as hist_mun_indenizacao,
        sum(is_m) over w_m                                  as hist_mun_is,
        sum(apol_m) over w_m                                as hist_mun_apolices,
        sum(indz_m) over w_m                                as hist_mun_indenizadas,
        sum((apol_m > 0)::int) over w_m                     as hist_mun_safras_com_apolice,
        sum(ind_r) over w_r                                 as hist_meso_indenizacao,
        sum(is_r) over w_r                                  as hist_meso_is,
        sum(ind_u) over w_u                                 as hist_uf_indenizacao,
        sum(is_u) over w_u                                  as hist_uf_is,
        lag(is_m) over (partition by cd_municipio_ibge, ciclo order by safra_inicio)
                                                            as is_safra_anterior,
        lag(area_m) over (partition by cd_municipio_ibge, ciclo order by safra_inicio)
                                                            as area_segurada_safra_anterior_ha
    from base
    window
        w_m as (partition by cd_municipio_ibge, ciclo order by safra_inicio
                rows between unbounded preceding and 1 preceding),
        w_r as (partition by cd_municipio_ibge, ciclo order by safra_inicio
                rows between unbounded preceding and 1 preceding),
        w_u as (partition by cd_municipio_ibge, ciclo order by safra_inicio
                rows between unbounded preceding and 1 preceding)
),

final as (
    select
        cd_municipio_ibge, ciclo, safra_inicio,
        hist_mun_indenizacao / nullif(hist_mun_is, 0)       as hist_mun_taxa_perda,
        hist_mun_indenizadas / nullif(hist_mun_apolices, 0) as hist_mun_frequencia,
        coalesce(hist_mun_is, 0)                            as hist_mun_is,
        coalesce(hist_mun_apolices, 0)                      as hist_mun_apolices,
        coalesce(hist_mun_safras_com_apolice, 0)            as hist_mun_safras_com_apolice,
        hist_meso_indenizacao / nullif(hist_meso_is, 0)     as hist_meso_taxa_perda,
        hist_uf_indenizacao / nullif(hist_uf_is, 0)         as hist_uf_taxa_perda,
        coalesce(is_safra_anterior, 0)                      as is_safra_anterior,
        coalesce(area_segurada_safra_anterior_ha, 0)        as area_segurada_safra_anterior_ha
    from acumulado
)

select * from final
