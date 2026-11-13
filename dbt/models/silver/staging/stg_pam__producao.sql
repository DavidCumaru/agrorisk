{#
    PAM (IBGE/SIDRA) por município × ano × produto, no formato largo. Grão: município × ano ×
    produto. Símbolos do SIDRA: '-' = zero absoluto (área/produção 0; rendimento NULL, pois
    sem produção não há rendimento); '...' = dado não disponível (NULL).
#}
with

fonte as (
    select * from {{ source('bronze', 'pam_producao') }}
),

depara as (
    select * from {{ ref('seed_cultura_depara') }} where fonte = 'pam'
),

tipado as (
    select
        trim(cd_municipio)                                  as cd_municipio_ibge,
        cast(ano as integer)                                as ano,
        cast(tabela as varchar)                             as tabela_sidra,
        cast(produto_id as varchar)                         as produto_id,
        variavel_id,
        valor                                               as valor_fonte,
        case
            when valor = '-' then 0.0
            when regexp_full_match(valor, '\d+(\.\d+)?') then cast(valor as double)
        end                                                 as valor_num
    from fonte
),

largo as (
    select
        cd_municipio_ibge,
        ano,
        tabela_sidra,
        produto_id,
        max(valor_num) filter (where variavel_id = '109')  as area_plantada_ha,
        max(valor_num) filter (where variavel_id = '216')  as area_colhida_ha,
        max(valor_num) filter (where variavel_id = '214')  as producao_t,
        max(valor_num) filter (where variavel_id = '112' and valor_fonte <> '-')
                                                            as rendimento_kg_ha
    from tipado
    group by all
),

final as (
    select
        l.*,
        d.cultura,
        d.ciclo
    from largo as l
    inner join depara as d on l.produto_id = d.valor_fonte
)

select * from final
