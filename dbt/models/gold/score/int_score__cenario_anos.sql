{#
    Quais anos de clima compõem cada cenário (dim_cenario):
    - base: as safras da normal climatológica 1991-2020 (todas as fases ENSO);
    - la_nina / el_nino: as safras simuladas cuja primavera foi daquela fase (1991 em diante);
    - estresse_p95: todas as safras simuladas; o cenário é o P95 dessa distribuição.
#}
with

anos as (
    select distinct safra_clima::integer as safra_clima, fase_enso_clima
    from {{ source('ml', 'score_simulacao') }}
    where safra_ref::integer = {{ var('safra_referencia') }}
),

cenarios as (
    select * from {{ ref('dim_cenario') }}
)

select c.cenario, a.safra_clima, a.fase_enso_clima
from cenarios as c
inner join anos as a
    on (c.cenario = 'base' and a.safra_clima between 1991 and 2020)
    or (c.fase_enso_filtro is not null and a.fase_enso_clima = c.fase_enso_filtro)
    or (c.cenario = 'estresse_p95')
