"""Dashboard de risco climático da carteira de crédito rural (Streamlit).

    uv run streamlit run app/dashboard.py

Lê o mesmo snapshot e usa as mesmas funções (servico.repositorio) que a API: o número do
dashboard e o da API são sempre iguais. Quando a DAG publica um snapshot novo, a próxima
interação já o mostra.
"""

from __future__ import annotations

import os
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from servico import config
from servico.formato import brl, pct
from servico.repositorio import Repositorio, SnapshotIndisponivel

# Paleta de referência (validada para daltonismo): série principal, segunda série, rampa
# sequencial de um tom para magnitude e par divergente com meio neutro para variação.
AZUL, LARANJA = "#2a78d6", "#eb6834"
RAMPA = ["#cde2fb", "#9ec5f4", "#6da7ec", "#3987e5", "#256abf", "#184f95", "#0d366b"]
DIVERGENTE = [(0.0, "#256abf"), (0.5, "#f0efec"), (1.0, "#d03b3b")]
STATUS = {  # status nunca só por cor: ícone + rótulo
    "ok": ("green", ":material/check_circle:", "ok"),
    "atencao": ("orange", ":material/warning:", "atenção"),
    "alerta": ("red", ":material/error:", "alerta"),
    "aguardando": ("gray", ":material/hourglass_empty:", "aguardando"),
    "info": ("blue", ":material/info:", "informativo"),
}
NOME_CULTURA = {"todas": "Todas", "soja": "Soja", "milho": "Milho", "trigo": "Trigo"}
NOME_NIVEL = {
    "SUL": "Sul (PR+SC+RS)",
    "PR": "Paraná",
    "SC": "Santa Catarina",
    "RS": "Rio Grande do Sul",
}
LIMITACOES = """
- **Subestima os extremos:** na validação, o modelo previu 64% da perda da seca de 2021/22, e a
  geada quase não aparece no clima de grade (~55 km).
- **Proxy, não inadimplência:** a taxa de perda do seguro (PSR) mede choque de renda do
  produtor; a perda "do crédito" é exposição a choque climático, não PD.
- **Seleção:** o PSR cobre só apólices subvencionadas.
- **Cenários ENSO** usam 10 a 12 safras cada: a média condicional tem erro de amostragem.
- **Fração mitigada por seguro** é parâmetro de política (padrão 0 = perda bruta).
"""


@st.cache_resource
def repositorio(raiz: str) -> Repositorio:
    return Repositorio(Path(raiz))


def layout_grafico(fig: go.Figure, altura: int = 360) -> go.Figure:
    fig.update_layout(
        height=altura,
        margin={"l": 8, "r": 8, "t": 36, "b": 8},
        barcornerradius=4,
        showlegend=False,
        hoverlabel={"bgcolor": "white"},
    )
    fig.update_yaxes(showgrid=True, gridwidth=1, zeroline=False)
    fig.update_xaxes(showgrid=False)
    return fig


def badge_status(status: str | None, prefixo: str = "") -> None:
    cor, icone, rotulo = STATUS.get(status or "", ("gray", ":material/help:", "sem dados"))
    st.badge(f"{prefixo}{rotulo}", icon=icone, color=cor)


# ------------------------------------------------------------------------- abas
def aba_carteira(r: Repositorio) -> None:
    c1, c2 = st.columns(2)
    nivel = c1.segmented_control(
        "Nível",
        list(NOME_NIVEL),
        default="SUL",
        required=True,
        format_func=NOME_NIVEL.get,
        key="cart_nivel",
    )
    cultura = c2.segmented_control(
        "Cultura",
        list(NOME_CULTURA),
        default="todas",
        required=True,
        format_func=NOME_CULTURA.get,
        key="cart_cult",
    )
    a = r.risco_carteira(nivel, cultura).set_index("cenario")
    nomes = r.cenarios().set_index("cenario")["nm_cenario"]
    base = a.loc["base"]

    k = st.columns(4)
    k[0].metric(
        "Exposição de custeio",
        brl(base.exposicao_real),
        help=f"{int(base.municipios_com_credito)} municípios com crédito",
        border=True,
    )
    for col, cen in zip(k[1:], ["base", "la_nina", "estresse_p95"], strict=True):
        linha = a.loc[cen]
        delta = (
            None
            if cen == "base"
            else pct(linha.perda_esperada_bruta / base.perda_esperada_bruta - 1, 0, sinal=True)
            + " vs base"
        )
        col.metric(
            f"Perda esperada — {nomes[cen]}",
            brl(linha.perda_esperada_bruta),
            delta=delta,
            delta_color="inverse",
            border=True,
            help=f"Taxa {pct(linha.taxa_perda_esperada, 2)} da exposição",
        )

    g1, g2 = st.columns([3, 2])
    with g1:
        ordem = list(r.cenarios()["cenario"])
        d = a.reindex(ordem)
        fig = go.Figure(
            go.Bar(
                x=[nomes[c] for c in ordem],
                y=d["perda_esperada_bruta"] / 1e6,
                marker_color=AZUL,
                width=0.55,
                text=[
                    f"{brl(v)} · {pct(t, 1)}"
                    for v, t in zip(d.perda_esperada_bruta, d.taxa_perda_esperada, strict=True)
                ],
                textposition="outside",
                cliponaxis=False,
                hovertemplate="%{x}<br>%{text}<extra></extra>",
            )
        )
        fig.update_layout(title="Perda climática esperada por cenário (R$ mi)")
        st.plotly_chart(layout_grafico(fig), key="cart_barras")
    with g2:
        st.markdown("**Risco sistêmico**")
        if pd.notna(base.perda_p95_diversificada):
            st.metric(
                "P95 da carteira (ano ruim de 1 em 20, clima base)",
                brl(base.perda_p95_diversificada),
            )
            st.metric(
                "Benefício de diversificação",
                pct(base.beneficio_diversificacao, 0),
                help="1 − P95 da carteira / soma dos P95 municipais. Baixo = os "
                "municípios têm o ano ruim juntos.",
            )
        st.metric(
            "Concentração: 10% dos municípios respondem por",
            pct(base.concentracao_top10, 0) + " da perda",
        )
        st.caption("No cenário de estresse, a perda esperada já é o P95 de cada município.")

    ag = r.dados().agregado
    ag = ag[(ag.nivel != "SUL") & (ag.cultura != "todas")]
    if ag.empty:
        return
    st.markdown("**Taxa de perda esperada por UF e cultura**")
    tab = (
        ag.pivot_table(index=["nivel", "cultura"], columns="cenario", values="taxa_perda_esperada")
        .reindex(columns=ordem)
        .rename(columns=nomes.to_dict())
    )
    st.dataframe(
        tab.reset_index().rename(columns={"nivel": "UF", "cultura": "Cultura"}),
        hide_index=True,
        # "percent" formata no idioma do navegador (vírgula decimal em pt-BR)
        column_config={c: st.column_config.NumberColumn(c, format="percent") for c in nomes},
    )


def aba_mapa(r: Repositorio) -> None:
    geo = r.geometria()
    if geo is None:
        st.info("Snapshot sem malha municipal (rode `python -m ingestion.run ibge_malha`).")
        return
    c1, c2, c3 = st.columns([2, 3, 3])
    cultura = c1.segmented_control(
        "Cultura",
        list(NOME_CULTURA),
        default="soja",
        required=True,
        format_func=NOME_CULTURA.get,
        key="mapa_cult",
    )
    nomes = r.cenarios().set_index("cenario")["nm_cenario"]
    cenario = c2.segmented_control(
        "Cenário",
        list(nomes.index),
        default="la_nina",
        required=True,
        format_func=nomes.get,
        key="mapa_cen",
    )
    metricas = {
        "taxa": "Taxa esperada (%)",
        "perda": "Perda esperada (R$ mi)",
        "variacao": "Variação vs base (%)",
    }
    metrica = c3.segmented_control(
        "Métrica",
        list(metricas),
        default="taxa",
        required=True,
        format_func=metricas.get,
        key="mapa_met",
    )

    d = r.risco_por_municipio(cenario, cultura)
    base = r.risco_por_municipio("base", cultura).set_index("cd_municipio_ibge")
    d["taxa"] = 100 * d["taxa_perda_esperada"]
    d["perda"] = d["perda_esperada_bruta"] / 1e6
    d["variacao"] = 100 * (
        d["perda_esperada_bruta"] / d["cd_municipio_ibge"].map(base["perda_esperada_bruta"]) - 1
    )
    if metrica == "variacao" and cenario == "base":
        st.info("A variação é relativa ao cenário base: escolha outro cenário.")
        return
    if metrica != "taxa":  # sem crédito não há perda: fica fora da escala
        d.loc[d["exposicao_real"] <= 0, metrica] = None
    d["exposicao_txt"] = d["exposicao_real"].map(brl)
    d["perda_txt"] = d["perda_esperada_bruta"].map(brl)
    d["taxa_txt"] = d["taxa_perda_esperada"].map(lambda v: pct(v, 2))

    escala: dict = {"color_continuous_scale": RAMPA}
    if metrica == "variacao":
        lim = float(d["variacao"].abs().quantile(0.98))
        escala = {
            "color_continuous_scale": DIVERGENTE,
            "range_color": (-lim, lim),
            "color_continuous_midpoint": 0,
        }
    else:
        escala["range_color"] = (0, float(d[metrica].quantile(0.99)))
    fig = px.choropleth(
        d,
        geojson=geo,
        locations="cd_municipio_ibge",
        featureidkey="properties.cd_municipio_ibge",
        color=metrica,
        hover_name="nm_municipio",
        custom_data=["uf", "taxa_txt", "perda_txt", "exposicao_txt"],
        labels={metrica: metricas[metrica]},
        **escala,
    )
    fig.update_traces(
        marker_line_width=0.2,
        marker_line_color="rgba(255,255,255,0.5)",
        hovertemplate="<b>%{hovertext}</b> (%{customdata[0]})<br>taxa esperada %{customdata[1]}"
        "<br>perda esperada %{customdata[2]}<br>exposição %{customdata[3]}<extra></extra>",
    )
    fig.update_geos(fitbounds="locations", visible=False)
    fig.update_layout(
        height=640,
        margin={"l": 0, "r": 0, "t": 0, "b": 0},
        coloraxis_colorbar={"title": "", "thickness": 12},
    )
    st.plotly_chart(fig, key="mapa")
    st.caption(
        "Municípios sem crédito da cultura: a taxa é a média simples dos ciclos; perda e "
        "variação ficam em branco. Escala cortada no P99 (P98 na variação) para os extremos "
        "não apagarem o resto do mapa."
    )


def aba_municipio(r: Repositorio) -> None:
    mun = r.municipios()
    opcoes = list(mun["cd_municipio_ibge"])
    rotulo = dict(
        zip(mun["cd_municipio_ibge"], mun["nm_municipio"] + " (" + mun["uf"] + ")", strict=True)
    )
    c1, c2 = st.columns([3, 2])
    padrao = opcoes.index("4104808") if "4104808" in opcoes else 0  # Cascavel (PR)
    cd = c1.selectbox("Município", opcoes, index=padrao, format_func=rotulo.get, key="mun_cd")
    cultura = c2.segmented_control(
        "Cultura",
        ["soja", "milho", "trigo"],
        default="soja",
        required=True,
        format_func=NOME_CULTURA.get,
        key="mun_cult",
    )

    st.markdown("**Simular uma operação de custeio**")
    s1, s2 = st.columns(2)
    valor = s1.number_input(
        "Valor do crédito (R$)",
        min_value=10_000.0,
        max_value=1e9,
        value=1_000_000.0,
        step=50_000.0,
        format="%.0f",
        key="mun_valor",
    )
    seguro_pct = s2.slider(
        "Parte da perda coberta por seguro", 0, 100, 0, 5, format="%d%%", key="mun_seguro"
    )
    seguro = seguro_pct / 100
    av = r.avaliar_operacao(cd, cultura, valor, seguro)

    k = st.columns(3)
    with k[0]:
        st.markdown("Faixa de risco (taxa no cenário base)")
        cores = {"baixa": "green", "moderada": "blue", "alta": "orange", "muito_alta": "red"}
        st.badge(av.faixa_risco.replace("_", " "), color=cores[av.faixa_risco])
        st.caption(
            f"Percentil {av.percentil_taxa_base:.0%} entre os municípios com crédito de {cultura}."
        )
    cen = {c.cenario: c for c in av.cenarios}
    k[1].metric(
        "Perda esperada — base",
        brl(cen["base"].perda_esperada_liquida),
        help="Líquida da fração coberta por seguro.",
        border=True,
    )
    k[2].metric("Perda esperada — La Niña", brl(cen["la_nina"].perda_esperada_liquida), border=True)

    nomes = [c.nm_cenario for c in av.cenarios]
    fig = go.Figure()
    fig.add_bar(
        x=nomes,
        y=[c.perda_esperada_liquida for c in av.cenarios],
        name="Perda esperada",
        marker_color=AZUL,
        width=0.5,
        hovertemplate="%{x}<br>perda esperada R$ %{y:,.0f}<extra></extra>",
    )
    if any(c.perda_esperada_p90_modelo is not None for c in av.cenarios):
        fig.add_scatter(
            x=nomes,
            y=[
                None
                if c.perda_esperada_p90_modelo is None
                else c.perda_esperada_p90_modelo * (1 - seguro)
                for c in av.cenarios
            ],
            mode="markers",
            name="P90 do modelo (incerteza)",
            marker={"color": LARANJA, "size": 11, "symbol": "line-ew-open", "line": {"width": 3}},
            hovertemplate="%{x}<br>P90 do modelo R$ %{y:,.0f}<extra></extra>",
        )
    fig.update_layout(title="Perda da operação por cenário (R$)", showlegend=True)
    layout_grafico(fig, 340).update_layout(showlegend=True, legend={"orientation": "h", "y": -0.15})
    st.plotly_chart(fig, key="mun_barras")
    for obs in av.observacoes:
        st.caption(f":material/info: {obs}")

    st.markdown(f"**Carteira atual de {cultura} no município**")
    det = r.risco_municipio(cd, cultura)
    st.dataframe(
        det[
            [
                "nm_cenario",
                "anos_clima",
                "exposicao_real",
                "taxa_perda_esperada",
                "perda_esperada_bruta",
                "perda_esperada_p90_modelo",
                "ranking_perda",
            ]
        ].round({"exposicao_real": 0, "perda_esperada_bruta": 0, "perda_esperada_p90_modelo": 0}),
        hide_index=True,
        column_config={
            "nm_cenario": "Cenário",
            "anos_clima": "Anos de clima",
            "exposicao_real": st.column_config.NumberColumn("Exposição (R$)", format="localized"),
            "taxa_perda_esperada": st.column_config.NumberColumn("Taxa esperada", format="percent"),
            "perda_esperada_bruta": st.column_config.NumberColumn(
                "Perda esperada (R$)", format="localized"
            ),
            "perda_esperada_p90_modelo": st.column_config.NumberColumn(
                "Perda P90 do modelo (R$)", format="localized"
            ),
            "ranking_perda": st.column_config.NumberColumn("Posição no ranking"),
        },
    )


def aba_modelo(r: Repositorio) -> None:
    m = r.manifest()
    c = st.columns(4)
    c[0].metric("Snapshot", m["snapshot_id"])
    c[1].metric("Modelo", (m.get("modelo") or "—").replace("agrorisk_taxa_perda_", ""))
    c[2].metric(
        "Safra de referência", f"{m['safra_referencia']}/{str(m['safra_referencia'] + 1)[-2:]}"
    )
    c[3].metric("Scoring", (m.get("dt_score") or "—")[:16].replace("T", " "))

    mon = r.monitoramento()
    st.subheader("Monitoramento")
    if mon is None:
        st.info("Ainda sem relatório de monitoramento neste snapshot.")
    else:
        badge_status(mon["status"], "status geral: ")
        if mon.get("secoes"):
            cols = st.columns(len(mon["secoes"]))
            for col, (secao, status) in zip(cols, mon["secoes"].items(), strict=True):
                with col:
                    st.caption(secao)
                    badge_status(status)
        if mon["alertas"]:
            st.markdown("**Alertas**\n" + "\n".join(f"- {a}" for a in mon["alertas"]))
        bt = mon["backtest"]
        if bt["status"] == "aguardando":
            st.caption(f":material/hourglass_empty: Backtest: {bt['mensagem']}")
        with st.expander("Deriva das features pré-plantio (PSI)"):
            st.dataframe(pd.DataFrame(mon["deriva"]), hide_index=True)
            st.caption(
                "Referência: as 3 últimas safras de treino. Status só sobe quando o PSI "
                "passa do limiar (0,10 atenção; 0,25 alerta) e do P90 típico da feature."
            )
        with st.expander("Frescor das fontes"):
            st.dataframe(pd.DataFrame(mon["frescor"]), hide_index=True)

    st.subheader("Limitações")
    st.markdown(LIMITACOES)


def main() -> None:
    st.set_page_config(
        page_title="AgroRisk — risco climático da carteira",
        layout="wide",
        page_icon=":material/agriculture:",
    )
    raiz = os.getenv("AGRORISK_SERVING_DIR", str(config.SERVING_DIR))
    r = repositorio(raiz)
    try:
        m = r.manifest()
    except SnapshotIndisponivel:
        st.error(
            "Nenhum snapshot publicado. Rode `python -m servico.snapshot` (ou a DAG score_risco)."
        )
        st.stop()
    st.title("AgroRisk — risco climático da carteira de custeio")
    st.caption(
        f"Safra {m['safra_referencia']}/{str(m['safra_referencia'] + 1)[-2:]} · PR, SC e RS · "
        f"soja, milho e trigo · R$ do mês-base do IPCA · snapshot {m['snapshot_id']}"
    )
    carteira, mapa, municipio, modelo = st.tabs(
        ["Carteira", "Mapa", "Município e operação", "Modelo e dados"]
    )
    with carteira:
        aba_carteira(r)
    with mapa:
        aba_mapa(r)
    with municipio:
        aba_municipio(r)
    with modelo:
        aba_modelo(r)


main()
