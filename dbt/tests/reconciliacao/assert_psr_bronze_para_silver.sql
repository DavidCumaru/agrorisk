{#
    Bronze -> Silver (PSR): a única perda permitida é a deduplicação por id_proposta.
    Falha (retorna linha) se a Silver tiver qualquer número diferente de ids distintos do Bronze.
#}
with

bronze as (
    select count(*) as linhas, count(distinct ID_PROPOSTA) as ids_distintos
    from {{ source('bronze', 'psr_apolices') }}
),

silver as (
    select count(*) as linhas from {{ ref('stg_psr__apolices') }}
)

select
    bronze.linhas        as linhas_bronze,
    bronze.ids_distintos as ids_distintos_bronze,
    silver.linhas        as linhas_silver
from bronze
cross join silver
where silver.linhas <> bronze.ids_distintos
