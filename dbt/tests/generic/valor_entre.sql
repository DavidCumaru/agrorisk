{#
    Teste genérico de faixa (sem depender de pacotes externos):
      - valor_entre:
          min_value: 0
          max_value: 1
    Falha nas linhas com valor fora de [min_value, max_value]; nulos são ignorados
    (use not_null para eles). Use `config: {where: ...}` para restringir o escopo.
#}
{% test valor_entre(model, column_name, min_value=none, max_value=none) %}

select {{ column_name }}
from {{ model }}
where {{ column_name }} is not null
  and (
      false
      {% if min_value is not none %} or {{ column_name }} < {{ min_value }} {% endif %}
      {% if max_value is not none %} or {{ column_name }} > {{ max_value }} {% endif %}
  )

{% endtest %}
