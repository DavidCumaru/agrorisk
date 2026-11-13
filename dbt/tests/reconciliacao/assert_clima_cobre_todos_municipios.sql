{{ config(tags=["base_completa"]) }}
{#
    Cobertura do clima no escopo inteiro:
    1. todo município do IBGE tem série diária;
    2. todo município tem plantio de referência para os 4 ciclos;
    3. no miolo da série (safras de 1991 até 2 anos antes do último dia observado), todo
       município × ciclo tem todas as safras presentes e com janela completa.
    As bordas ficam de fora de propósito: a safra que já terminou depende da data de plantio
    de cada município (ex.: trigo plantado em abril já foi colhido; em junho, talvez não).
#}
with

municipios as (
    select cd_municipio_ibge from {{ ref('stg_ibge__municipios') }}
),

limites as (
    select 1991 as primeira_safra, extract(year from max(dt)) - 2 as ultima_safra
    from {{ ref('stg_power__clima_diario') }}
),

sem_clima as (
    select m.cd_municipio_ibge, cast(null as varchar) as ciclo, 'sem clima diário' as problema
    from municipios as m
    left join (select distinct cd_municipio_ibge from {{ ref('stg_power__clima_diario') }}) as c
        using (cd_municipio_ibge)
    where c.cd_municipio_ibge is null
),

plantio_incompleto as (
    select cd_municipio_ibge, cast(null as varchar) as ciclo, 'plantio sem os 4 ciclos' as problema
    from {{ ref('int_zarc__plantio_referencia') }}
    group by all
    having count(distinct ciclo) <> 4
),

miolo as (
    select
        f.cd_municipio_ibge,
        f.ciclo,
        count(*) filter (where f.flag_ciclo_completo)       as completas,
        any_value(l.ultima_safra - l.primeira_safra + 1)    as esperadas
    from {{ ref('fct_clima_municipio_safra') }} as f
    cross join limites as l
    where f.safra_inicio between l.primeira_safra and l.ultima_safra
    group by all
),

miolo_incompleto as (
    select cd_municipio_ibge, ciclo, 'safra incompleta ou ausente no miolo da série' as problema
    from miolo
    where completas <> esperadas
)

select * from sem_clima
union all select * from plantio_incompleto
union all select * from miolo_incompleto
