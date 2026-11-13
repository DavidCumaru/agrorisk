{# Staging -> escopo (MDCR): nenhum contrato de soja/milho/trigo pode se perder nos joins. #}
with

esperado as (
    select count(*) as linhas, sum(c.vl_custeio) as valor
    from {{ ref('stg_mdcr__custeio_municipio') }} as c
    inner join {{ ref('seed_cultura_depara') }} as d
        on d.fonte = 'mdcr' and c.cd_produto = d.valor_fonte
    where c.uf in ({{ "'" ~ var('ufs_escopo') | join("', '") ~ "'" }})
),

obtido as (
    select count(*) as linhas, sum(vl_custeio) as valor
    from {{ ref('int_mdcr__custeio_escopo') }}
)

select esperado.*, obtido.linhas as linhas_obtidas, obtido.valor as valor_obtido
from esperado
cross join obtido
where esperado.linhas <> obtido.linhas
   or abs(esperado.valor - obtido.valor) > 0.01
