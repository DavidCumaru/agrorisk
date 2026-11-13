{#
    Ano-safra a partir de uma data de referência e da regra do seed_calendario_safra.

    safra_inicio = ano(data) + (desloc_antes_corte  se mês(data) <  mes_corte
                                desloc_a_partir_corte se mês(data) >= mes_corte)
    Ex.: soja (corte=4, -1, 0): proposta em 2023-08 -> 2023 (safra 2023/24);
         em 2024-02 -> 2023. Trigo (corte=10, 0, +1): 2023-05 -> 2023; 2023-11 -> 2024.
    `cal` é o alias do seed_calendario_safra no join.
#}
{% macro safra_inicio(data_ref, cal='cal') -%}
    extract(year from {{ data_ref }})
    + case when extract(month from {{ data_ref }}) < {{ cal }}.mes_corte
           then {{ cal }}.desloc_antes_corte
           else {{ cal }}.desloc_a_partir_corte end
{%- endmacro %}

{% macro rotulo_safra(safra_inicio) -%}
    cast({{ safra_inicio }} as varchar) || '/' || right(cast({{ safra_inicio }} + 1 as varchar), 2)
{%- endmacro %}
