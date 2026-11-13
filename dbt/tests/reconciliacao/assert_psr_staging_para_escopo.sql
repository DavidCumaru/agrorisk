{#
    Staging -> escopo (PSR): os joins com seeds (de-para, calendário) não podem perder linhas.
    Toda apólice do PR/SC/RS com cultura mapeada no de-para tem que chegar ao modelo de escopo.
#}
with

esperado as (
    select count(*) as linhas
    from {{ ref('stg_psr__apolices') }} as a
    inner join {{ ref('seed_cultura_depara') }} as d
        on d.fonte = 'psr' and a.cultura_fonte = d.valor_fonte
    where a.uf in ({{ "'" ~ var('ufs_escopo') | join("', '") ~ "'" }})
),

obtido as (
    select count(*) as linhas from {{ ref('int_psr__apolices_escopo') }}
)

select esperado.linhas as esperado, obtido.linhas as obtido
from esperado
cross join obtido
where esperado.linhas <> obtido.linhas
