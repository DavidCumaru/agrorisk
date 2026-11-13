{#
    Todo ciclo precisa ter municípios com zoneamento próprio. Se um ciclo inteiro cair no
    fallback (mediana da UF/escopo), é sinal de que o MAPA renomeou a cultura na tábua
    (já aconteceu: "Milho" -> "Milho 1ª Safra", "Trigo Sequeiro" -> "Trigo") e o
    seed_cultura_depara precisa ser atualizado.
#}
select ciclo, count(*) filter (where origem_plantio = 'zarc_municipio') as municipios_zoneados
from {{ ref('int_zarc__plantio_referencia') }}
group by all
having count(*) filter (where origem_plantio = 'zarc_municipio') = 0
