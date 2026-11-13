{#
    Fase 5: a exposição estressada é exatamente o crédito da safra de referência, e todo
    município × cultura com crédito tem os 4 cenários. Cada linha retornada é uma falha.
#}
with

credito as (
    select coalesce(sum(vl_custeio_real), 0) as total
    from {{ ref('fct_credito_custeio') }}
    where safra_inicio = {{ var('safra_referencia') }}
),

por_cenario as (
    select cenario, coalesce(sum(exposicao_real), 0) as total
    from {{ ref('fct_score_risco') }}
    group by all
),

exposicao as (
    select
        'exposição do cenário ' || p.cenario || ' difere do crédito da safra' as falha,
        p.total - c.total as diferenca
    from por_cenario as p
    cross join credito as c
    where abs(p.total - c.total) > 1
),

cenarios_incompletos as (
    select
        'município × cultura com crédito sem os 4 cenários: ' || cd_municipio_ibge || ' ' || cultura,
        count(*) - 4
    from {{ ref('fct_score_risco') }}
    where exposicao_real > 0
    group by cd_municipio_ibge, cultura
    having count(distinct cenario) <> 4
),

participacao as (
    select
        'participação dos ciclos não soma 1: ' || cd_municipio_ibge || ' ' || cultura,
        sum(participacao_ciclo) - 1
    from {{ ref('int_score__exposicao_ciclo') }}
    group by cd_municipio_ibge, cultura
    having abs(sum(participacao_ciclo) - 1) > 1e-9
)

select * from exposicao
union all select * from cenarios_incompletos
union all select * from participacao
