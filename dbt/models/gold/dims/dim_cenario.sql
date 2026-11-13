{# Dimensão cenário climático (Fase 5). Grão: cenário. Origem: seed_cenario. #}
select
    cenario,
    nome            as nm_cenario,
    ordem,
    fase_enso_filtro,
    quantil,
    descricao
from {{ ref('seed_cenario') }}
