{#
    Conversões do formato brasileiro, com versões por adapter (adapter.dispatch) para o
    mesmo modelo rodar em DuckDB e Snowflake (docs/adr/0001).

    br_num: '1.234,56' -> 1234.56 ; '-' e '' -> NULL ; texto inválido -> NULL
    br_date: 'dd/mm/aaaa' -> DATE ; '-' e '' -> NULL
#}

{% macro br_num(column) -%}
    {{ return(adapter.dispatch('br_num', 'agrorisk')(column)) }}
{%- endmacro %}

{% macro default__br_num(column) -%}
    try_cast(replace(replace(nullif(nullif(trim({{ column }}), '-'), ''), '.', ''), ',', '.') as double)
{%- endmacro %}

{% macro snowflake__br_num(column) -%}
    try_to_double(replace(replace(nullif(nullif(trim({{ column }}), '-'), ''), '.', ''), ',', '.'))
{%- endmacro %}


{% macro br_date(column) -%}
    {{ return(adapter.dispatch('br_date', 'agrorisk')(column)) }}
{%- endmacro %}

{% macro default__br_date(column) -%}
    cast(try_strptime(nullif(nullif(trim({{ column }}), '-'), ''), '%d/%m/%Y') as date)
{%- endmacro %}

{% macro snowflake__br_date(column) -%}
    try_to_date(nullif(nullif(trim({{ column }}), '-'), ''), 'DD/MM/YYYY')
{%- endmacro %}
