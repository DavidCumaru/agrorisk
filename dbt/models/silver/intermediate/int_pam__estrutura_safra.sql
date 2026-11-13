{#
    Produtividade "conhecida no plantio", por município × ciclo × safra.

    Sem vazamento: a PAM do ano y é publicada por volta de setembro de y+1. Na data de plantio
    P, o último ano disponível é ano(P) - 1 se P for de outubro em diante; senão, ano(P) - 2.
    Janela: os 10 últimos anos disponíveis.

    - rend_media_10a_kg_ha: nível médio da produtividade
    - rend_tendencia_kg_ha_ano: inclinação da regressão rendimento ~ ano (ganho tecnológico)
    - rend_cv_residual_10a: desvio dos resíduos dessa regressão / média, a volatilidade em
      torno da tendência. É o risco de produção histórico do município, sem confundir com a
      melhoria tecnológica.
    Milho por safra só existe a partir de 2003 (SIDRA 839): janelas anteriores têm menos anos.
#}
with

plantio as (
    select cd_municipio_ibge, ciclo, safra_inicio, dt_plantio
    from {{ ref('int_fenologia__janelas') }}
    where ordem_fase = 1
),

pam as (
    select * from {{ ref('stg_pam__producao') }} where ciclo <> 'milho_sem_ciclo'
),

limites as (
    select
        *,
        extract(year from dt_plantio)
            - case when extract(month from dt_plantio) >= 10 then 1 else 2 end
                                                            as ultimo_ano_pam
    from plantio
),

janela as (
    select
        l.cd_municipio_ibge, l.ciclo, l.safra_inicio, l.ultimo_ano_pam,
        p.ano, p.rendimento_kg_ha, p.area_plantada_ha
    from limites as l
    left join pam as p
        on p.cd_municipio_ibge = l.cd_municipio_ibge
       and p.ciclo = l.ciclo
       and p.ano between l.ultimo_ano_pam - 9 and l.ultimo_ano_pam
),

agregado as (
    select
        cd_municipio_ibge, ciclo, safra_inicio,
        any_value(ultimo_ano_pam)                                       as ultimo_ano_pam,
        count(rendimento_kg_ha)                                         as pam_anos_com_producao,
        avg(rendimento_kg_ha)                                           as rend_media_10a_kg_ha,
        regr_slope(rendimento_kg_ha, ano)                               as rend_tendencia_kg_ha_ano,
        -- erro-padrão dos resíduos: sqrt((Syy - Sxy²/Sxx) / (n - 2))
        case when regr_count(rendimento_kg_ha, ano) >= 5 and regr_sxx(rendimento_kg_ha, ano) > 0
             then sqrt(greatest(regr_syy(rendimento_kg_ha, ano)
                                - regr_sxy(rendimento_kg_ha, ano) ^ 2 / regr_sxx(rendimento_kg_ha, ano), 0)
                       / (regr_count(rendimento_kg_ha, ano) - 2))
                  / nullif(avg(rendimento_kg_ha), 0)
        end                                                             as rend_cv_residual_10a,
        max(area_plantada_ha) filter (where ano = ultimo_ano_pam)       as area_plantada_ultimo_ano_ha,
        max(rendimento_kg_ha) filter (where ano = ultimo_ano_pam)       as rend_ultimo_ano_kg_ha
    from janela
    group by all
)

select * from agregado
