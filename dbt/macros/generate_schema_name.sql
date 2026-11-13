{#
    Usa o schema configurado (bronze/silver/gold) literalmente, em vez do padrão do dbt
    "<target_schema>_<custom_schema>". Deixa os nomes limpos para quem conecta via BI.
#}
{% macro generate_schema_name(custom_schema_name, node) -%}
    {%- if custom_schema_name is none -%}
        {{ target.schema }}
    {%- else -%}
        {{ custom_schema_name | trim }}
    {%- endif -%}
{%- endmacro %}
