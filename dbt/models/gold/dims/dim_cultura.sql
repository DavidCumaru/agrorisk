{#
    Dimensão cultura no grão de ciclo (soja, milho 1ª, milho 2ª, trigo) mais o milho sem ciclo
    da MDCR, que não separa as safras. Traz o nome de cada cultura em cada fonte.
#}
with

ciclos as (
    select * from {{ ref('seed_ciclo') }}
),

depara as (
    select * from {{ ref('seed_cultura_depara') }}
),

duracao as (
    select ciclo, max(dia_fim) as duracao_ciclo_dias from {{ ref('seed_fenologia') }} group by all
),

nomes as (
    select
        ciclo,
        string_agg(valor_fonte, ' | ') filter (where fonte = 'psr')     as nm_cultura_psr,
        string_agg(valor_fonte, ' | ') filter (where fonte = 'mdcr')    as cd_produto_mdcr,
        string_agg(valor_fonte, ' | ') filter (where fonte = 'pam')     as cd_produto_pam,
        string_agg(valor_fonte, ' | ') filter (where fonte = 'zarc')    as nm_cultura_zarc
    from depara
    group by all
),

grade as (
    select ciclo, cultura, quantil_plantio from ciclos
    union all
    select 'milho_sem_ciclo', 'milho', null
),

final as (
    select
        g.ciclo,
        g.cultura,
        case g.ciclo
            when 'soja' then 'Soja'
            when 'milho_1a_safra' then 'Milho 1ª safra'
            when 'milho_2a_safra' then 'Milho 2ª safra (safrinha)'
            when 'trigo' then 'Trigo'
            when 'milho_sem_ciclo' then 'Milho (1ª + 2ª safra)'
        end                                                 as nm_exibicao,
        case g.ciclo
            when 'soja' then 'verao'
            when 'milho_1a_safra' then 'verao'
            when 'milho_2a_safra' then 'safrinha'
            when 'trigo' then 'inverno'
            else 'verao_e_safrinha'
        end                                                 as estacao,
        d.duracao_ciclo_dias,
        g.quantil_plantio,
        n.nm_cultura_psr,
        n.cd_produto_mdcr,
        n.cd_produto_pam,
        n.nm_cultura_zarc
    from grade as g
    left join duracao as d using (ciclo)
    left join nomes as n using (ciclo)
)

select * from final
