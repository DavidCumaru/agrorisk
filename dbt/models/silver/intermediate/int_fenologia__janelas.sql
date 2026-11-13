{#
    Janelas fenológicas de cada safra. Grão: município × ciclo × safra × fase.

    Plantio: dia/mês de referência do ZARC (int_zarc__plantio_referencia), no ano civil que a
    regra de ano-safra (seed_calendario_safra, fonte psr) associa à safra. Ex.: milho 2ª plantado
    em fevereiro pertence à safra que começou no ano anterior.
    Fases: deslocamentos em dias a partir do plantio (seed_fenologia; aproximações agronômicas).
    A mesma data de plantio é usada em todos os anos: o objetivo é comparar o clima de cada safra
    na mesma janela do calendário, não reconstruir o plantio real de cada ano.
#}
with

plantio as (
    select * from {{ ref('int_zarc__plantio_referencia') }}
),

calendario as (
    select * from {{ ref('seed_calendario_safra') }} where fonte = 'psr'
),

fases as (
    select * from {{ ref('seed_fenologia') }}
),

safras as (
    -- de 1990 (milho 2ª de 1990/91 é plantado em 1991, dentro da série) até o ano corrente
    select cast(range as integer) as safra_inicio
    from range(1990, extract(year from current_date) + 1)
),

datas_plantio as (
    select
        p.*,
        s.safra_inicio,
        make_date(
            s.safra_inicio - case when p.mes_plantio < c.mes_corte
                                  then c.desloc_antes_corte
                                  else c.desloc_a_partir_corte end,
            p.mes_plantio,
            p.dia_plantio
        )                                                   as dt_plantio
    from plantio as p
    cross join safras as s
    inner join calendario as c on p.ciclo = c.ciclo
),

final as (
    select
        d.cd_municipio_ibge,
        d.uf,
        d.ciclo,
        d.cultura,
        d.safra_inicio,
        d.dt_plantio,
        d.origem_plantio,
        d.zarc_decendios_risco20,
        f.fase,
        f.ordem                                             as ordem_fase,
        cast(d.dt_plantio + f.dia_inicio * interval 1 day as date)  as dt_inicio,
        cast(d.dt_plantio + f.dia_fim * interval 1 day as date)     as dt_fim_exclusivo,
        f.dia_fim - f.dia_inicio                            as dias_fase
    from datas_plantio as d
    inner join fases as f on d.ciclo = f.ciclo
)

select * from final
