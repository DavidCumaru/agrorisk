{#
    Unicidade de uma combinação de colunas (equivalente ao dbt_utils.unique_combination_of_columns,
    sem dependência de pacote externo).
#}
{% test combinacao_unica(model, columns) %}

select {{ columns | join(', ') }}, count(*) as n
from {{ model }}
group by {{ columns | join(', ') }}
having count(*) > 1

{% endtest %}
