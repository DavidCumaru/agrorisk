{#
    Silver -> Gold: fatos e marts precisam bater com a Silver em contagem e valor, descontadas
    só as exclusões documentadas. Fecha a cadeia Bronze -> Silver -> Gold pedida no brief.
    Cada linha retornada é uma verificação que não bateu.
#}
with

checagens as (

    -- 1. fct_apolice_psr = int_psr__apolices_escopo (mesmo grão, nenhuma apólice perdida)
    select
        'apolices: fct_apolice_psr x int_psr__apolices_escopo' as checagem,
        (select count(*) from {{ ref('int_psr__apolices_escopo') }})::double as esperado,
        (select count(*) from {{ ref('fct_apolice_psr') }})::double as obtido

    union all
    select
        'IS nominal: fct_apolice_psr x int_psr__apolices_escopo',
        (select sum(vl_importancia_segurada) from {{ ref('int_psr__apolices_escopo') }}),
        (select sum(vl_importancia_segurada) from {{ ref('fct_apolice_psr') }})

    -- 2. fct_credito_custeio agrega sem perder valor
    union all
    select
        'custeio nominal: fct_credito_custeio x int_mdcr__custeio_escopo',
        (select sum(vl_custeio) from {{ ref('int_mdcr__custeio_escopo') }}),
        (select sum(vl_custeio) from {{ ref('fct_credito_custeio') }})

    -- 3. mart de BI reproduz os fatos
    union all
    select
        'custeio real: mart_exposicao_risco x fct_credito_custeio',
        (select sum(vl_custeio_real) from {{ ref('fct_credito_custeio') }}),
        (select sum(custeio_real) from {{ ref('mart_exposicao_risco') }})

    union all
    select
        'IS real (aptas): mart_exposicao_risco x fct_apolice_psr',
        (select sum(vl_importancia_segurada_real) from {{ ref('fct_apolice_psr') }} where flag_apto_alvo),
        (select sum(is_real) from {{ ref('mart_exposicao_risco') }})

    -- 4. mart de features: IS do alvo = apólices aptas nas safras com clima completo e >= 2006
    union all
    select
        'IS do alvo: mart_features_risco x fct_apolice_psr (safras com clima completo)',
        (
            select sum(a.vl_importancia_segurada)
            from {{ ref('fct_apolice_psr') }} as a
            inner join {{ ref('fct_clima_municipio_safra') }} as c
                using (cd_municipio_ibge, ciclo, safra_inicio)
            where a.flag_apto_alvo and c.flag_ciclo_completo and a.safra_inicio >= 2006
        ),
        (select sum(is_total) from {{ ref('mart_features_risco') }} where tem_alvo)
)

select *, obtido - esperado as diferenca
from checagens
where abs(obtido - esperado) > 0.01 * greatest(1, abs(esperado)) * 1e-6  -- tolerância de arredondamento
   or esperado is null
   or obtido is null
