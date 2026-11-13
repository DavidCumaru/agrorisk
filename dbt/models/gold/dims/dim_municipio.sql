{#
    Dimensão município. Grão: município do escopo (PR, SC, RS).
    Inclui o código SICOR do BCB (para cruzar com bases internas de crédito) e a célula da grade
    de clima: municípios na mesma célula têm séries idênticas, o que serve de bloco na validação
    espacial da Fase 4.
#}
with

municipios as (
    select * from {{ ref('stg_ibge__municipios') }}
),

malha as (
    select * from {{ ref('stg_ibge__malha_municipios') }}
),

bioma as (
    select * from {{ ref('stg_ibge__bioma') }}
),

uf as (
    select * from {{ ref('seed_uf') }}
),

sicor as (
    -- código do município no SICOR: o mais frequente nas linhas da MDCR
    select cd_municipio_ibge, mode(cd_municipio_bcb) as cd_municipio_sicor
    from {{ ref('stg_mdcr__custeio_municipio') }}
    group by all
),

celula as (
    -- assinatura de um ano inteiro de chuva identifica a célula MERRA-2 da POWER
    select
        cd_municipio_ibge,
        dense_rank() over (order by assinatura)             as celula_clima_id
    from (
        select cd_municipio_ibge, hash(string_agg(cast(prec_mm as varchar), ',' order by dt)) as assinatura
        from {{ ref('stg_power__clima_diario') }}
        where dt between '2020-01-01' and '2020-12-31'
        group by all
    )
),

final as (
    select
        m.cd_municipio_ibge,
        m.nm_municipio,
        m.uf,
        uf.uf_nome,
        uf.uf_codigo_ibge,
        m.cd_mesorregiao,
        m.nm_mesorregiao,
        m.cd_microrregiao,
        m.nm_microrregiao,
        m.cd_regiao_intermediaria,
        m.nm_regiao_intermediaria,
        m.cd_regiao_imediata,
        m.nm_regiao_imediata,
        b.bioma,
        g.ponto_lat,
        g.ponto_lon,
        g.metodo_ponto,
        g.area_km2_aprox,
        c.celula_clima_id,
        s.cd_municipio_sicor
    from municipios as m
    left join uf on m.uf = uf.uf
    left join bioma as b using (cd_municipio_ibge)
    left join malha as g using (cd_municipio_ibge)
    left join celula as c using (cd_municipio_ibge)
    left join sicor as s using (cd_municipio_ibge)
)

select * from final
