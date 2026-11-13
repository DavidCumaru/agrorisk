{#
    Critério de pronto da Fase 3: mart_features_risco sem NULLs inesperados.

    Toda coluna precisa ser NOT NULL, exceto as listadas abaixo, e mesmo essas só podem ser
    NULL na situação declarada. As colunas são lidas do banco: uma coluna nova que surgir com
    NULL, sem regra aqui, quebra o build. Retorna coluna × quantidade de NULLs inesperados.
#}
{% set permitidos = {
    'is_total':                 'not tem_alvo',
    'is_total_real':            'not tem_alvo',
    'indenizacao':              'not tem_alvo',
    'indenizacao_real':         'not tem_alvo',
    'taxa_perda':               'not tem_alvo',
    'frequencia':               'not tem_alvo',
    'hist_mun_taxa_perda':      'hist_mun_apolices = 0',
    'hist_mun_frequencia':      'hist_mun_apolices = 0',
    'hist_meso_taxa_perda':     'hist_mun_apolices = 0',
    'hist_uf_taxa_perda':       'hist_meso_taxa_perda is null',
    'penetracao_seguro_area':   'area_plantada_ultimo_ano_ha = 0',
    'rend_media_10a_kg_ha':     'pam_anos_com_producao = 0',
    'rend_tendencia_kg_ha_ano': 'pam_anos_com_producao < 2',
    'rend_cv_residual_10a':     'pam_anos_com_producao < 5',
    'rend_ultimo_ano_kg_ha':    'area_plantada_ultimo_ano_ha = 0 or pam_anos_com_producao < 10',
} %}

{% set relacao = ref('mart_features_risco') %}
{% if execute %}
    {% set colunas = adapter.get_columns_in_relation(relacao) | map(attribute='name') | list %}
{% else %}
    {% set colunas = ['cd_municipio_ibge'] %}
{% endif %}

with

nulos as (
    {% for coluna in colunas %}
    select '{{ coluna }}' as coluna, count(*) as nulos_inesperados
    from {{ relacao }}
    where "{{ coluna }}" is null
      {% if coluna in permitidos %}and not ({{ permitidos[coluna] }}){% endif %}
    {% if not loop.last %}union all{% endif %}
    {% endfor %}
)

select * from nulos where nulos_inesperados > 0
