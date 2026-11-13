{#
    Data de plantio de referência por município × ciclo, a partir do ZARC. Grão: município × ciclo
    (todos os 1.191 municípios × 4 ciclos, mesmo sem zoneamento: ver origem_plantio).

    Regra: entre os decêndios com risco de 20% (o menor), em todas as combinações de grupo de
    ciclo × solo × nível de manejo, o quantil do ciclo (seed_ciclo.quantil_plantio) é o decêndio
    de plantio típico (0,5 = meio da janela; 0,25 = início). O quantil é calculado num índice
    rotacionado (seed_ciclo) para que janelas que atravessam o ano (milho 2ª: dez-mar) fiquem
    contíguas. Data = dia 5, 15 ou 25 do mês do decêndio (meio do decêndio).

    Sem zoneamento no município (milho 2ª safra fora do PR = 792; trigo = 137; milho 1ª = 9):
    mediana da UF; sem zoneamento na UF, mediana do escopo. Fica registrado em origem_plantio.
#}
with

janelas as (
    select * from {{ ref('stg_zarc__janelas_plantio') }} where risco_pct = 20
),

ciclos as (
    select * from {{ ref('seed_ciclo') }}
),

municipios as (
    select cd_municipio_ibge, uf from {{ ref('stg_ibge__municipios') }}
),

rotacionado as (
    select
        j.*,
        c.quantil_plantio,
        (j.decendio - c.decendio_inicio_ano_agricola + 36) % 36  as decendio_rot
    from janelas as j
    inner join ciclos as c on j.ciclo = c.ciclo
),

ordenado as (
    select
        *,
        row_number() over (partition by cd_municipio_ibge, ciclo order by decendio_rot) as posicao,
        count(*) over (partition by cd_municipio_ibge, ciclo)                          as total
    from rotacionado
),

por_municipio as (
    -- quantil discreto por posição (o quantile_disc do DuckDB exige constante, e o quantil
    -- varia por ciclo): menor valor cuja posição acumulada alcança quantil × total
    select
        cd_municipio_ibge,
        ciclo,
        min(decendio_rot) filter (where posicao >= greatest(ceil(quantil_plantio * total), 1))
                                                            as decendio_rot_mediana,
        count(distinct decendio)                            as zarc_decendios_risco20
    from ordenado
    group by all
),

por_uf as (
    select m.uf, p.ciclo, quantile_disc(p.decendio_rot_mediana, 0.5) as decendio_rot_mediana
    from por_municipio as p
    inner join municipios as m using (cd_municipio_ibge)
    group by all
),

por_escopo as (
    select ciclo, quantile_disc(decendio_rot_mediana, 0.5) as decendio_rot_mediana
    from por_municipio
    group by all
),

grade as (
    select m.cd_municipio_ibge, m.uf, c.ciclo, c.cultura, c.decendio_inicio_ano_agricola
    from municipios as m
    cross join ciclos as c
),

escolhido as (
    select
        g.*,
        coalesce(p.decendio_rot_mediana, u.decendio_rot_mediana, e.decendio_rot_mediana)
                                                            as decendio_rot_ref,
        case
            when p.decendio_rot_mediana is not null then 'zarc_municipio'
            when u.decendio_rot_mediana is not null then 'mediana_uf'
            else 'mediana_escopo'
        end                                                 as origem_plantio,
        coalesce(p.zarc_decendios_risco20, 0)               as zarc_decendios_risco20
    from grade as g
    left join por_municipio as p using (cd_municipio_ibge, ciclo)
    left join por_uf as u on g.uf = u.uf and g.ciclo = u.ciclo
    left join por_escopo as e on g.ciclo = e.ciclo
),

final as (
    select
        cd_municipio_ibge,
        uf,
        ciclo,
        cultura,
        origem_plantio,
        zarc_decendios_risco20,
        (decendio_rot_ref + decendio_inicio_ano_agricola - 1) % 36 + 1  as decendio_plantio,
        ((decendio_rot_ref + decendio_inicio_ano_agricola - 1) % 36) // 3 + 1
                                                            as mes_plantio,
        (((decendio_rot_ref + decendio_inicio_ano_agricola - 1) % 36) % 3) * 10 + 5
                                                            as dia_plantio
    from escolhido
)

select * from final
