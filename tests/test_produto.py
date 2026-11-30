"""Serving (snapshot), regras de decisão, API, monitoramento e dashboard, sobre um snapshot
sintético com as mesmas colunas da Gold (sem banco, sem rede)."""

from __future__ import annotations

import itertools
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from streamlit.testing.v1 import AppTest

from api.main import criar_app
from ml import monitoramento as mon
from servico import decisao, snapshot
from servico.formato import brl, pct
from servico.repositorio import NaoEncontrado, Repositorio

CENARIOS = [
    ("base", "Base (climatologia)", 1),
    ("la_nina", "La Niña", 2),
    ("el_nino", "El Niño", 3),
    ("estresse_p95", "Estresse severo (P95)", 4),
]
MUNICIPIOS = [
    ("4104808", "Cascavel", "PR"),
    ("4318002", "São Borja", "RS"),
    ("4202404", "Blumenau", "SC"),
]
MULT = {"base": 1.0, "la_nina": 1.6, "el_nino": 0.9, "estresse_p95": 2.2}


def _tabelas(fator: float = 1.0) -> dict[str, pd.DataFrame]:
    linhas = []
    for i, (cd, nome, uf) in enumerate(MUNICIPIOS):
        for j, cultura in enumerate(["soja", "milho", "trigo"]):
            exposicao = 0.0 if (cd == "4202404" and cultura == "trigo") else 1e6 * (i + j + 1)
            for cen, nm, ordem in CENARIOS:
                taxa = fator * 0.01 * (i + 1) * MULT[cen]
                linhas.append(
                    {
                        "cd_municipio_ibge": cd,
                        "nm_municipio": nome,
                        "uf": uf,
                        "nm_mesorregiao": f"Meso {uf}",
                        "bioma": "Mata Atlântica",
                        "ponto_lat": -25.0,
                        "ponto_lon": -52.0,
                        "cultura": cultura,
                        "safra_referencia": 2025,
                        "cenario": cen,
                        "nm_cenario": nm,
                        "ordem_cenario": ordem,
                        "anos_clima": 30,
                        "exposicao_real": exposicao,
                        "taxa_perda_esperada": taxa,
                        "perda_esperada_bruta": exposicao * taxa,
                        "perda_esperada_liquida": exposicao * taxa,
                        "perda_p95_bruta": exposicao * taxa * 2,
                        "perda_esperada_p90_modelo": exposicao * taxa * 3,
                        "variacao_vs_base": MULT[cen] - 1,
                        "ranking_perda": 1,
                        "fracao_mitigada_seguro": 0.0,
                    }
                )
    rc = pd.DataFrame(linhas)
    agregado = []
    grupos = []  # mesmos grouping sets do mart: (UF ou SUL) × (cultura ou todas)
    for (cen, nivel), g in [
        *(((c, "SUL"), g) for c, g in rc.groupby("cenario")),
        *rc.groupby(["cenario", "uf"]),
    ]:
        grupos += [
            (cen, nivel, "todas", g),
            *((cen, nivel, cu, gg) for cu, gg in g.groupby("cultura")),
        ]
    for cen, nivel, cultura, gg in grupos:
        exp, perda = gg["exposicao_real"].sum(), gg["perda_esperada_bruta"].sum()
        if exp > 0:
            agregado.append(
                {
                    "cenario": cen,
                    "nivel": nivel,
                    "cultura": cultura,
                    "anos_clima": 30,
                    "municipios_com_credito": int((gg["exposicao_real"] > 0).sum()),
                    "exposicao_real": exp,
                    "perda_esperada_bruta": perda,
                    "perda_esperada_liquida": perda,
                    "taxa_perda_esperada": perda / exp,
                    "perda_p95_diversificada": perda * 1.5,
                    "soma_p95_municipal": perda * 2,
                    "beneficio_diversificacao": 0.25,
                    "concentracao_top10": 0.4,
                    "safra_referencia": 2025,
                    "fracao_mitigada_seguro": 0.0,
                }
            )
    cen = pd.DataFrame(
        [
            {
                "cenario": c,
                "nm_cenario": n,
                "ordem": o,
                "fase_enso_filtro": None,
                "quantil": None,
                "descricao": f"cenário {c}",
            }
            for c, n, o in CENARIOS
        ]
    )
    return {"risco_cenarios": rc, "risco_agregado": pd.DataFrame(agregado), "cenarios": cen}


GEOMETRIA = {
    "type": "FeatureCollection",
    "features": [
        {
            "type": "Feature",
            "properties": {"cd_municipio_ibge": cd},
            "geometry": {
                "type": "Polygon",
                "coordinates": [[[x, -25], [x, -24], [x + 1, -24], [x + 1, -25], [x, -25]]],
            },
        }
        for x, (cd, _, _) in zip((-53, -52, -51), MUNICIPIOS, strict=True)
    ],
}
MODELO = {
    "modelo": "agrorisk_taxa_perda_clima@v3",
    "modelo_p90": "p90@v3",
    "dt_score": "2026-11-13T17:44:51",
}


def _publicar(raiz: Path, fator: float = 1.0, minuto: int = 0, **kw) -> str:
    agora = datetime(2026, 11, 13, 18, minuto, tzinfo=UTC)
    return snapshot.publicar(_tabelas(fator), MODELO, raiz=raiz, agora=agora, **kw)


@pytest.fixture
def raiz(tmp_path: Path) -> Path:
    _publicar(
        tmp_path,
        geometria=GEOMETRIA,
        monitoramento={
            "status": "ok",
            "secoes": {},
            "alertas": [],
            "deriva": [],
            "frescor": [],
            "backtest": {"status": "aguardando", "mensagem": "aguardando"},
        },
    )
    return tmp_path


# ------------------------------------------------------------------------- snapshot
def test_publish_swaps_pointer_and_keeps_previous_versions(tmp_path: Path) -> None:
    v1 = _publicar(tmp_path, minuto=0)
    v2 = _publicar(tmp_path, minuto=1)
    assert snapshot.versao_atual(tmp_path) == v2
    assert snapshot.versao_anterior(tmp_path) == v1
    manifest = json.loads((snapshot.diretorio(v2, tmp_path) / "manifest.json").read_text("utf-8"))
    assert manifest["linhas"]["risco_cenarios"] == 36
    assert manifest["modelo"] == MODELO["modelo"]


def test_invalid_snapshot_is_rejected_and_production_stays(tmp_path: Path) -> None:
    v1 = _publicar(tmp_path)
    ruim = _tabelas()
    ruim["risco_cenarios"] = ruim["risco_cenarios"].query("cenario != 'el_nino'")
    with pytest.raises(snapshot.SnapshotInvalido, match="cenários"):
        snapshot.publicar(ruim, MODELO, raiz=tmp_path, agora=datetime(2026, 11, 14, tzinfo=UTC))
    assert snapshot.versao_atual(tmp_path) == v1


def test_validation_catches_rate_out_of_bounds_and_exposure_mismatch() -> None:
    t = _tabelas()
    t["risco_cenarios"].loc[0, "taxa_perda_esperada"] = 1.5
    t["risco_agregado"].loc[t["risco_agregado"]["nivel"] == "SUL", "exposicao_real"] *= 2
    problemas = " | ".join(snapshot.validar(t))
    assert "fora de [0, 1]" in problemas
    assert "exposição do Sul" in problemas


def test_cleanup_never_removes_the_served_version(tmp_path: Path) -> None:
    versoes = [_publicar(tmp_path, minuto=m) for m in range(4)]
    (tmp_path / "ATUAL").write_text(versoes[0], encoding="utf-8")  # rollback para a mais antiga
    removidas = snapshot.limpar(tmp_path, manter=2)
    assert versoes[0] not in removidas
    assert snapshot.listar_versoes(tmp_path) == [versoes[0], *versoes[2:]]


def test_geometry_is_oriented_clockwise_for_plotly(tmp_path: Path) -> None:
    anti_horario = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "properties": {"codarea": "4104808"},
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 1], [0, 0]]],
                },
            }
        ],
    }
    (tmp_path / "malha_PR.geojson").write_text(json.dumps(anti_horario), encoding="utf-8")
    anel = snapshot.simplificar_malha(tmp_path)["features"][0]["geometry"]["coordinates"][0]
    area = sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in itertools.pairwise(anel))
    assert area < 0  # área com sinal negativa = horário


# ----------------------------------------------------------------------- repositório
def test_repository_reloads_when_a_new_snapshot_is_published(raiz: Path) -> None:
    r = Repositorio(raiz)
    antes = (
        r.risco_carteira("SUL", "todas").set_index("cenario").loc["base", "perda_esperada_bruta"]
    )
    _publicar(raiz, fator=2.0, minuto=5)
    depois = (
        r.risco_carteira("SUL", "todas").set_index("cenario").loc["base", "perda_esperada_bruta"]
    )
    assert depois == pytest.approx(2 * antes)


def test_search_ignores_accents_and_case(raiz: Path) -> None:
    r = Repositorio(raiz)
    assert list(r.municipios("sao bor")["cd_municipio_ibge"]) == ["4318002"]
    with pytest.raises(NaoEncontrado):
        r.risco_municipio("9999999")


def test_ranking_all_crops_sums_exposure_and_loss(raiz: Path) -> None:
    r = Repositorio(raiz)
    rk = r.ranking("base", "todas")
    rc = _tabelas()["risco_cenarios"].query("cenario == 'base'")
    esperado = rc.groupby("cd_municipio_ibge")["perda_esperada_bruta"].sum().sort_values()
    assert list(rk["cd_municipio_ibge"]) == list(esperado.index[::-1])
    assert list(rk["posicao"]) == [1, 2, 3]


# --------------------------------------------------------------------------- decisão
def test_risk_band_boundaries() -> None:
    limiares = (0.01, 0.02, 0.03)
    assert decisao.classificar(0.005, limiares) == "baixa"
    assert decisao.classificar(0.01, limiares) == "moderada"  # limite inferior fechado
    assert decisao.classificar(0.025, limiares) == "alta"
    assert decisao.classificar(0.5, limiares) == "muito_alta"


def test_operation_loss_scales_with_credit_and_insurance(raiz: Path) -> None:
    r = Repositorio(raiz)
    a = r.avaliar_operacao("4318002", "soja", 100_000, 0.0)
    b = r.avaliar_operacao("4318002", "soja", 200_000, 0.25)
    for ca, cb in zip(a.cenarios, b.cenarios, strict=True):
        assert cb.perda_esperada_bruta == pytest.approx(2 * ca.perda_esperada_bruta)
        assert cb.perda_esperada_liquida == pytest.approx(0.75 * cb.perda_esperada_bruta)
    assert [c.cenario for c in a.cenarios] == ["base", "la_nina", "el_nino", "estresse_p95"]


def test_operation_without_local_credit_has_no_model_p90(raiz: Path) -> None:
    av = Repositorio(raiz).avaliar_operacao("4202404", "trigo", 50_000, 0.0)
    assert all(c.perda_esperada_p90_modelo is None for c in av.cenarios)
    assert any("sem crédito" in o for o in av.observacoes)


def test_operation_rejects_invalid_inputs(raiz: Path) -> None:
    r = Repositorio(raiz)
    with pytest.raises(ValueError, match="fracao"):
        r.avaliar_operacao("4318002", "soja", 1000, 1.5)


# ------------------------------------------------------------------------------- API
def test_api_health_without_snapshot(tmp_path: Path) -> None:
    c = TestClient(criar_app(Repositorio(tmp_path)))
    assert c.get("/saude").json()["status"] == "sem_snapshot"
    assert c.get("/cenarios").status_code == 503


def test_api_routes_return_snapshot_header_and_contracts(raiz: Path) -> None:
    c = TestClient(criar_app(Repositorio(raiz)))
    r = c.get("/municipios/4104808/risco", params={"cultura": "soja"})
    assert r.status_code == 200
    assert r.headers["x-agrorisk-snapshot"] == snapshot.versao_atual(raiz)
    assert [i["cenario"] for i in r.json()["itens"]] == [c for c, _, _ in CENARIOS]
    carteira = c.get("/carteira/risco", params={"nivel": "SUL"}).json()
    assert carteira[0]["cenario"] == "base"
    op = c.post(
        "/operacoes/avaliar",
        json={
            "cd_municipio_ibge": "4318002",
            "cultura": "milho",
            "valor_credito": 1e5,
            "fracao_mitigada_seguro": 0.5,
        },
    )
    assert op.status_code == 200
    assert op.json()["faixa_risco"] in {"baixa", "moderada", "alta", "muito_alta"}
    assert c.get("/saude").json()["monitoramento_status"] == "ok"


def test_api_errors(raiz: Path) -> None:
    c = TestClient(criar_app(Repositorio(raiz)))
    assert c.get("/municipios/9999999/risco").status_code == 404
    assert c.get("/carteira/ranking", params={"cenario": "seca"}).status_code == 422
    corpo = {"cd_municipio_ibge": "41", "cultura": "soja", "valor_credito": -5}
    assert c.post("/operacoes/avaliar", json=corpo).status_code == 422


def test_api_key_is_enforced_when_configured(raiz: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AGRORISK_API_KEY", "segredo-de-teste")
    c = TestClient(criar_app(Repositorio(raiz)))
    assert c.get("/cenarios").status_code == 401
    assert c.get("/cenarios", headers={"X-API-Key": "segredo-de-teste"}).status_code == 200
    assert c.get("/saude").status_code == 200  # health check fica aberto


# ---------------------------------------------------------------------- monitoramento
def test_psi_is_zero_for_same_distribution_and_large_for_shift() -> None:
    rng = np.random.default_rng(1)
    ref = pd.Series(rng.normal(size=5000))
    assert mon.psi_numerico(ref, pd.Series(rng.normal(size=5000))) < 0.02
    assert mon.psi_numerico(ref, pd.Series(rng.normal(1.0, size=5000))) > 0.25


def test_psi_counts_missing_values_as_drift() -> None:
    ref = pd.Series(np.arange(1000, dtype=float))
    atual = ref.copy()
    atual[:500] = np.nan  # a fonte passou a vir vazia pela metade
    assert mon.psi_numerico(ref, atual) > 0.25
    assert mon.psi_categorico(pd.Series(["a", "b"] * 50), pd.Series(["a"] * 100)) > 0.25


def test_empirical_threshold_silences_features_that_always_move() -> None:
    rng = np.random.default_rng(2)
    linhas = []
    for s in range(2006, 2026):
        for _ in range(300):
            linhas.append(
                {
                    "safra_inicio": s,
                    "estavel": rng.normal(),
                    "nivel_anual": s + rng.normal(scale=0.01),  # muda todo ano
                    "quebra": rng.normal(3.0 if s == 2025 else 0.0),
                }
            )
    df = pd.DataFrame(linhas)
    d = mon.deriva_features(df, 2025, (2006, 2023), ["estavel", "nivel_anual", "quebra"], [])
    status = d.set_index("feature")["status"]
    assert status["estavel"] == "ok"
    assert status["nivel_anual"] == "ok"  # PSI alto, mas típico da feature
    assert status["quebra"] == "alerta"


def _manifest(pasta: Path, quando: datetime) -> None:
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / "_manifest.json").write_text(
        json.dumps({"p": {"recorded_at": quando.isoformat()}}), encoding="utf-8"
    )


def test_freshness_against_sla(tmp_path: Path) -> None:
    agora = datetime(2026, 11, 13, tzinfo=UTC)
    _manifest(tmp_path / "psr", agora - timedelta(days=3))
    _manifest(tmp_path / "ipca", agora - timedelta(days=50))
    _manifest(tmp_path / "pam", agora - timedelta(days=900))
    sla = {"psr": 10, "ipca": 35, "pam": 400, "enso": 35}
    f = mon.frescor_bronze(tmp_path, agora, sla).set_index("fonte")["status"]
    assert f.to_dict() == {"psr": "ok", "ipca": "atencao", "pam": "alerta", "enso": "alerta"}


def test_stability_flags_large_change_but_not_new_reference_season() -> None:
    def ag(perda: float, safra: int = 2025) -> pd.DataFrame:
        return pd.DataFrame(
            [
                {
                    "nivel": "SUL",
                    "cultura": "todas",
                    "cenario": "base",
                    "perda_esperada_bruta": perda,
                    "safra_referencia": safra,
                }
            ]
        )

    assert mon.variacao_vs_producao(ag(170), ag(100))["status"].iloc[0] == "alerta"
    assert mon.variacao_vs_producao(ag(110), ag(100))["status"].iloc[0] == "ok"
    assert mon.variacao_vs_producao(ag(170, 2026), ag(100))["status"].iloc[0] == "info"
    assert mon.variacao_vs_producao(ag(170), None).empty


def test_backtest_waits_until_next_season_matures() -> None:
    mart = pd.DataFrame(
        {
            "safra_inicio": [2023, 2024],
            "flag_alvo_maduro": [True, False],
            "is_total": [1.0, 1.0],
            "taxa_perda": [0.1, 0.2],
            "dt_fim_ciclo": pd.to_datetime(["2024-04-01", "2025-07-05"]),
            "dt_corte_psr": pd.to_datetime(["2025-08-21", "2025-08-21"]),
        }
    )
    bt = mon.backtest(mart, ultima_treino=2023)
    assert bt["status"] == "aguardando"
    assert bt["madura_com_corte_psr_a_partir_de"] == "2026-07-05"
    assert mon.safra_max_treino({"parametros_treino": {"safras": "2006-2023"}}) == 2023


# --------------------------------------------------------------- formato e dashboard
def test_brazilian_number_formatting() -> None:
    assert brl(26_960_000_000) == "R$ 26,96 bi"
    assert brl(642_700_000) == "R$ 643 mi"
    assert brl(23_098) == "R$ 23 mil"
    assert brl(float("nan")) == "—"
    assert pct(0.0238) == "2,4%"
    assert pct(0.64, 0, sinal=True) == "+64%"


def test_dashboard_renders_all_tabs_without_errors(
    raiz: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("AGRORISK_SERVING_DIR", str(raiz))
    at = AppTest.from_file(
        str(Path(__file__).parents[1] / "app" / "dashboard.py"), default_timeout=60
    ).run()
    assert not at.exception
    assert any(m.label.startswith("Exposição") for m in at.metric)
    at.selectbox(key="mun_cd").set_value("4202404").run()
    at.segmented_control(key="mun_cult").set_value("trigo").run()
    at.segmented_control(key="mapa_met").set_value("variacao").run()
    assert not at.exception
