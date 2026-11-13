{#
    Exposição de crédito de custeio da safra de referência, por município × ciclo.
    Soja e trigo: o ciclo é a própria cultura. Milho: a MDCR não separa 1ª e 2ª safra, então
    o valor é dividido pela participação de cada ciclo na área plantada de milho do município
    no último ano da PAM com área (fallback: participação da UF; sem milho na PAM: tudo na 1ª).
    Limitação: área não é valor; o custo por hectare do milho de verão é maior que o da
    safrinha, então a divisão tende a subestimar a exposição da 1ª safra.
#}
with

credito as (
    select cd_municipio_ibge, uf, cultura, sum(vl_custeio_real) as custeio_real
    from {{ ref('fct_credito_custeio') }}
    where safra_inicio = {{ var('safra_referencia') }}
    group by all
),

pam_milho as (
    select cd_municipio_ibge, ano, ciclo, coalesce(area_plantada_ha, 0) as area_ha
    from {{ ref('stg_pam__producao') }}
    where ciclo in ('milho_1a_safra', 'milho_2a_safra')
),

ultimo_ano as (
    select cd_municipio_ibge, max(ano) as ano
    from pam_milho
    group by all
    having sum(area_ha) > 0
),

participacao_municipio as (
    select
        p.cd_municipio_ibge,
        sum(p.area_ha) filter (where p.ciclo = 'milho_1a_safra') / sum(p.area_ha) as part_1a
    from pam_milho as p
    inner join ultimo_ano as u using (cd_municipio_ibge, ano)
    group by all
    having sum(p.area_ha) > 0
),

participacao_uf as (
    select
        m.uf,
        sum(p.area_ha) filter (where p.ciclo = 'milho_1a_safra') / sum(p.area_ha) as part_1a
    from pam_milho as p
    inner join {{ ref('stg_ibge__municipios') }} as m using (cd_municipio_ibge)
    where p.ano = (select max(ano) from pam_milho)
    group by all
),

ciclos as (
    select * from (values
        ('soja', 'soja'), ('trigo', 'trigo'),
        ('milho', 'milho_1a_safra'), ('milho', 'milho_2a_safra')
    ) as t(cultura, ciclo)
),

final as (
    select
        c.cd_municipio_ibge,
        c.uf,
        c.cultura,
        k.ciclo,
        {{ var('safra_referencia') }}                       as safra_referencia,
        case
            when c.cultura <> 'milho' then 1.0
            when k.ciclo = 'milho_1a_safra' then coalesce(pm.part_1a, pu.part_1a, 1.0)
            else 1 - coalesce(pm.part_1a, pu.part_1a, 1.0)
        end                                                 as participacao_ciclo,
        case
            when c.cultura <> 'milho' then 'cultura_sem_ciclo'
            when pm.part_1a is not null then 'pam_municipio'
            when pu.part_1a is not null then 'pam_uf'
            else 'sem_milho_na_pam'
        end                                                 as origem_alocacao,
        c.custeio_real
    from credito as c
    inner join ciclos as k using (cultura)
    left join participacao_municipio as pm using (cd_municipio_ibge)
    left join participacao_uf as pu on pu.uf = c.uf
)

select
    *,
    custeio_real * participacao_ciclo                       as exposicao_real
from final
