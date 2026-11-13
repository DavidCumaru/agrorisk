{#
    Apólices do MVP (PR/SC/RS × soja, milho 1ª e 2ª safra, trigo) com cultura harmonizada,
    ano-safra e valores em R$ do mês-base do IPCA. Grão: apólice.

    Data de referência do ano-safra: dt_proposta. É a única data de contratação válida em
    todos os anos (a vigência de 2006-2015 é placeholder) e, no PSR, a vigência começa na
    contratação, não no plantio (verificado no cruzamento proposta × vigência).
#}
with

apolices as (
    select * from {{ ref('stg_psr__apolices') }}
),

depara as (
    select * from {{ ref('seed_cultura_depara') }} where fonte = 'psr'
),

cal as (
    select * from {{ ref('seed_calendario_safra') }} where fonte = 'psr'
),

ipca as (
    select * from {{ ref('stg_ipca__mensal') }}
),

escopo as (
    select
        a.*,
        d.cultura,
        d.ciclo
    from apolices as a
    inner join depara as d on a.cultura_fonte = d.valor_fonte
    where a.uf in ({{ "'" ~ var('ufs_escopo') | join("', '") ~ "'" }})
),

com_safra as (
    select
        e.*,
        cast({{ safra_inicio('e.dt_proposta') }} as integer) as safra_inicio
    from escopo as e
    inner join cal on e.ciclo = cal.ciclo
),

final as (
    select
        s.*,
        {{ rotulo_safra('s.safra_inicio') }}                 as ano_safra,
        i.fator_para_base                                    as fator_ipca,
        s.vl_importancia_segurada * i.fator_para_base        as vl_importancia_segurada_real,
        s.vl_premio_liquido * i.fator_para_base              as vl_premio_liquido_real,
        s.vl_subvencao_federal * i.fator_para_base           as vl_subvencao_federal_real,
        -- limitação: a indenização é paga meses depois; deflacionar pelo mês da proposta
        -- superestima levemente o valor real. A taxa de perda (razão) não é afetada.
        s.vl_indenizacao * i.fator_para_base                 as vl_indenizacao_real,
        not (
            s.flag_geocodigo_invalido
            or s.flag_geocodigo_fora_da_uf
            or s.flag_is_nao_positiva
            or s.flag_indenizacao_maior_que_is
        )                                                    as flag_apto_alvo
    from com_safra as s
    left join ipca as i on date_trunc('month', s.dt_proposta) = i.dt_mes
)

select * from final
