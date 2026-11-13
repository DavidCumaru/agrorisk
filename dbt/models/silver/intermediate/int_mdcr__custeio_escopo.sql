{#
    Custeio do MVP (PR/SC/RS × soja, milho, trigo) com ano-safra e valores reais.
    Grão: o mesmo da fonte (município × produto × mês × programa × ... ).

    Milho: a MDCR não separa 1ª e 2ª safra (ciclo = milho_sem_ciclo). A alocação entre os
    ciclos fica para a Gold, com proporções do PSR/PAM; aqui não se inventa a divisão.
    Ficam de fora: milho silagem (5081, forrageira) e operações de cooperativa (ex.: 0841),
    que não são custeio de lavoura.
#}
with

custeio as (
    select * from {{ ref('stg_mdcr__custeio_municipio') }}
),

depara as (
    select * from {{ ref('seed_cultura_depara') }} where fonte = 'mdcr'
),

cal as (
    select * from {{ ref('seed_calendario_safra') }} where fonte = 'mdcr'
),

ipca as (
    select * from {{ ref('stg_ipca__mensal') }}
),

escopo as (
    select
        c.*,
        d.cultura,
        d.ciclo
    from custeio as c
    inner join depara as d on c.cd_produto = d.valor_fonte
    where c.uf in ({{ "'" ~ var('ufs_escopo') | join("', '") ~ "'" }})
),

com_safra as (
    select
        e.*,
        cast({{ safra_inicio('e.dt_mes_emissao') }} as integer) as safra_inicio
    from escopo as e
    inner join cal on e.ciclo = cal.ciclo
),

final as (
    select
        s.*,
        {{ rotulo_safra('s.safra_inicio') }}                 as ano_safra,
        i.fator_para_base                                    as fator_ipca,
        s.vl_custeio * i.fator_para_base                     as vl_custeio_real
    from com_safra as s
    left join ipca as i on s.dt_mes_emissao = i.dt_mes
)

select * from final
