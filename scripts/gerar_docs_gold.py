"""Gera a documentação versionada da camada Gold a partir dos artefatos do dbt.

    cd dbt && uv run dbt docs generate --profiles-dir .   # manifest.json e catalog.json
    uv run python scripts/gerar_docs_gold.py              # regenera os .md
    uv run python scripts/gerar_docs_gold.py --verificar  # só confere (usado no CI)

Saídas (sempre derivadas do projeto, nunca editadas à mão):
- docs/lineage.md: diagrama Mermaid do lineage Bronze -> Silver -> Gold -> consumidores
  (o GitHub renderiza Mermaid direto no Markdown);
- docs/dicionario_gold.md: dicionário de dados de todos os modelos Gold (descrição, tipo e
  testes de cada coluna).
"""

from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / "dbt" / "target"
DOCS = ROOT / "docs"

CAMADAS = (
    ("bronze", "Bronze (Parquet)"),
    ("seed", "Seeds (regras de negócio)"),
    ("silver", "Silver"),
    ("gold", "Gold"),
    ("exposure", "Consumidores"),
)


def _camada(node: dict) -> str:
    rt = node["resource_type"]
    if rt == "source":
        return "bronze"
    if rt in ("seed", "exposure"):
        return rt
    return node["config"].get("schema") or "silver"


def _rotulo(node: dict) -> str:
    return node.get("label") or node["name"]


def gerar_lineage(manifest: dict) -> str:
    nodes = {**manifest["nodes"], **manifest["sources"], **manifest.get("exposures", {})}
    relevantes = {
        uid: n
        for uid, n in nodes.items()
        if n["resource_type"] in ("model", "source", "seed", "exposure")
        and n.get("package_name", "agrorisk") == "agrorisk"
    }
    ids = {uid: f"n{i}" for i, uid in enumerate(sorted(relevantes))}
    por_camada: dict[str, list[str]] = defaultdict(list)
    for uid, n in relevantes.items():
        por_camada[_camada(n)].append(uid)

    linhas = ["```mermaid", "flowchart LR"]
    for chave, titulo in CAMADAS:
        if not por_camada.get(chave):
            continue
        linhas.append(f'  subgraph {chave}["{titulo}"]')
        linhas.append("    direction TB")
        for uid in sorted(por_camada[chave], key=lambda u: relevantes[u]["name"]):
            linhas.append(f'    {ids[uid]}["{_rotulo(relevantes[uid])}"]')
        linhas.append("  end")
    arestas = set()
    for uid, n in relevantes.items():
        for pai in n.get("depends_on", {}).get("nodes", []):
            if pai in ids:
                arestas.add((ids[pai], ids[uid]))
    linhas += [f"  {a} --> {b}" for a, b in sorted(arestas)]
    linhas.append("```")

    cabecalho = [
        "# Lineage do AgroRisk",
        "",
        "> Gerado por `scripts/gerar_docs_gold.py` a partir do `manifest.json` do dbt.",
        "> Não edite à mão.",
        "> A versão navegável (com SQL, testes e colunas) é o `dbt docs`: o CI publica o HTML",
        "> estático como artefato `dbt-docs` em cada execução; localmente, `dbt docs serve`.",
        "",
        f"{len(relevantes)} nós: fontes Bronze, seeds, modelos Silver/Gold e consumidores.",
        "",
    ]
    return "\n".join(cabecalho + linhas) + "\n"


def gerar_dicionario(manifest: dict, catalog: dict) -> str:
    tipos = {
        uid: {c.lower(): v["type"] for c, v in n["columns"].items()}
        for uid, n in catalog.get("nodes", {}).items()
    }
    testes: dict[tuple[str, str], list[str]] = defaultdict(list)
    for n in manifest["nodes"].values():
        if n["resource_type"] != "test" or not n.get("column_name"):
            continue
        nome = n.get("test_metadata", {}).get("name", "singular")
        for dep in n.get("depends_on", {}).get("nodes", []):
            testes[(dep, n["column_name"].lower())].append(nome)

    gold = sorted(
        (uid, n)
        for uid, n in manifest["nodes"].items()
        if n["resource_type"] == "model" and n["config"].get("schema") == "gold"
    )
    saida = [
        "# Dicionário de dados — camada Gold",
        "",
        "> Gerado por `scripts/gerar_docs_gold.py` a partir do `manifest.json` e do",
        "> `catalog.json` do dbt. Fonte da verdade: os arquivos `.yml` em `dbt/models/gold/`.",
        "",
        "| Modelo | Tipo | Colunas |",
        "|---|---|---|",
    ]
    for _, n in gold:
        tipo = (
            "dimensão"
            if n["name"].startswith("dim_")
            else ("fato" if n["name"].startswith("fct_") else "mart")
        )
        saida.append(f"| [`{n['name']}`](#{n['name']}) | {tipo} | {len(n['columns'])} |")
    for uid, n in gold:
        contrato = n["config"].get("contract", {}).get("enforced")
        saida += ["", f"## {n['name']}", "", " ".join(n["description"].split())]
        if contrato:
            saida += ["", "**Contrato de dados aplicado** (tipos verificados no build)."]
        saida += ["", "| Coluna | Tipo | Descrição | Testes |", "|---|---|---|---|"]
        for col, meta in n["columns"].items():
            tipo = tipos.get(uid, {}).get(col.lower(), meta.get("data_type") or "")
            desc = " ".join((meta.get("description") or "").split()).replace("|", "\\|")
            ts = ", ".join(sorted(set(testes.get((uid, col.lower()), [])))) or "—"
            saida.append(f"| `{col}` | {tipo} | {desc} | {ts} |")
    return "\n".join(saida) + "\n"


def colunas_sem_documentacao(manifest: dict, catalog: dict) -> dict[str, list[str]]:
    """Colunas Gold que existem no banco sem descrição, ou descritas mas inexistentes."""
    problemas = {}
    for uid, n in manifest["nodes"].items():
        if n["resource_type"] != "model" or n["config"].get("schema") != "gold":
            continue
        reais = {c.lower() for c in catalog.get("nodes", {}).get(uid, {}).get("columns", {})}
        documentadas = {
            c.lower() for c, v in n["columns"].items() if (v.get("description") or "").strip()
        }
        sem = sorted(reais - documentadas) + [f"{c} (órfã)" for c in sorted(documentadas - reais)]
        if sem:
            problemas[n["name"]] = sem
    return problemas


def main() -> None:
    manifest = json.loads((TARGET / "manifest.json").read_text(encoding="utf-8"))
    catalog = json.loads((TARGET / "catalog.json").read_text(encoding="utf-8"))
    problemas = colunas_sem_documentacao(manifest, catalog)
    if problemas:
        for modelo, cols in problemas.items():
            print(f"{modelo}: {cols}")
        raise SystemExit("Há colunas Gold sem descrição (o brief exige todas documentadas).")
    if "--verificar" in sys.argv:
        print("Documentação da Gold completa.")
        return
    (DOCS / "lineage.md").write_text(gerar_lineage(manifest), encoding="utf-8")
    (DOCS / "dicionario_gold.md").write_text(gerar_dicionario(manifest, catalog), encoding="utf-8")
    print("docs/lineage.md e docs/dicionario_gold.md atualizados")


if __name__ == "__main__":
    main()
