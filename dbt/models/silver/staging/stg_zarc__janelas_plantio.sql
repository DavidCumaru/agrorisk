{#
    Janelas de plantio do ZARC no formato longo, só para o escopo (PR/SC/RS; soja, milho 1ª e
    2ª safra, trigo sequeiro). Grão: município × ciclo × grupo de ciclo × solo ×
    nível de manejo × decêndio, apenas decêndios indicados (risco 20, 30 ou 40%). Manejo:
    sequeiro. O nível de manejo (NM1-NM4) passou a vir preenchido na tábua de 2025/26.
#}
with

fonte as (
    select * from {{ source('bronze', 'zarc_tabua_risco') }}
),

depara as (
    select * from {{ ref('seed_cultura_depara') }} where fonte = 'zarc'
),

escopo as (
    select
        f.*,
        d.cultura,
        d.ciclo
    from fonte as f
    inner join depara as d on trim(f.Nome_cultura) = d.valor_fonte
    where f.UF in ({{ "'" ~ var('ufs_escopo') | join("', '") ~ "'" }})
      and coalesce(nullif(trim(f.Cod_Outros_Manejos), ''), '1') = '1'  -- sequeiro
),

longo as (
    unpivot escopo
    on {% for i in range(1, 37) %}dec{{ i }}{{ "," if not loop.last }}{% endfor %}
    into name coluna_decendio value risco_txt
),

final as (
    select
        trim(geocodigo)                                     as cd_municipio_ibge,
        UF                                                  as uf,
        cultura,
        ciclo,
        trim(Cod_Ciclo)                                     as cd_grupo_ciclo,
        trim(Cod_Solo)                                      as cd_solo,
        coalesce(nullif(trim(Cod_NM), ''), '0')             as cd_nivel_manejo,  -- NM1-NM4; 0 = não informado
        cast(replace(coluna_decendio, 'dec', '') as integer) as decendio,
        cast(risco_txt as integer)                          as risco_pct,
        safra                                               as safra_zarc,
        trim(Portaria)                                      as portaria
    from longo
    where cast(risco_txt as integer) > 0
)

select * from final
