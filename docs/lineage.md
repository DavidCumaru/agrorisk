# Lineage do AgroRisk

> Gerado por `scripts/gerar_docs_gold.py` a partir do `manifest.json` do dbt.
> Não edite à mão.
> A versão navegável (com SQL, testes e colunas) é o `dbt docs`: o CI publica o HTML
> estático como artefato `dbt-docs` em cada execução; localmente, `dbt docs serve`.

48 nós: fontes Bronze, seeds, modelos Silver/Gold e consumidores.

```mermaid
flowchart LR
  subgraph bronze["Bronze (Parquet)"]
    direction TB
    n37["clima_power_diario"]
    n38["enso_oni"]
    n39["ibge_bioma"]
    n40["ibge_malha_municipios"]
    n41["ibge_municipios"]
    n42["ipca_sgs_433"]
    n43["mdcr_custeio_municipio_produto"]
    n44["mdcr_custeio_uf_produto"]
    n45["pam_producao"]
    n46["psr_apolices"]
    n47["zarc_tabua_risco"]
  end
  subgraph seed["Seeds (regras de negócio)"]
    direction TB
    n31["seed_calendario_safra"]
    n32["seed_cenario"]
    n33["seed_ciclo"]
    n34["seed_cultura_depara"]
    n35["seed_fenologia"]
    n36["seed_uf"]
  end
  subgraph silver["Silver"]
    direction TB
    n9["int_clima__mensal"]
    n10["int_clima__spi_mensal"]
    n11["int_enso__fases"]
    n12["int_fenologia__janelas"]
    n13["int_mdcr__custeio_escopo"]
    n14["int_pam__estrutura_safra"]
    n15["int_psr__apolices_escopo"]
    n16["int_psr__historico_safra"]
    n17["int_zarc__plantio_referencia"]
    n20["stg_ibge__bioma"]
    n21["stg_ibge__malha_municipios"]
    n22["stg_ibge__municipios"]
    n23["stg_ipca__mensal"]
    n24["stg_mdcr__custeio_municipio"]
    n25["stg_mdcr__custeio_uf"]
    n26["stg_noaa__oni"]
    n27["stg_pam__producao"]
    n28["stg_power__clima_diario"]
    n29["stg_psr__apolices"]
    n30["stg_zarc__janelas_plantio"]
  end
  subgraph gold["Gold"]
    direction TB
    n2["dim_cenario"]
    n3["dim_cultura"]
    n4["dim_municipio"]
    n5["dim_safra"]
    n6["fct_apolice_psr"]
    n7["fct_clima_municipio_safra"]
    n8["fct_credito_custeio"]
    n18["mart_exposicao_risco"]
    n19["mart_features_risco"]
  end
  subgraph exposure["Consumidores"]
    direction TB
    n0["Modelo de taxa de perda (pré-safra e com clima observado)"]
    n1["Painel de exposição ao risco climático"]
  end
  n10 --> n7
  n11 --> n5
  n11 --> n7
  n12 --> n14
  n12 --> n7
  n13 --> n5
  n13 --> n8
  n14 --> n19
  n15 --> n16
  n15 --> n5
  n15 --> n6
  n16 --> n19
  n17 --> n12
  n18 --> n1
  n19 --> n0
  n2 --> n0
  n20 --> n4
  n21 --> n4
  n22 --> n16
  n22 --> n17
  n22 --> n4
  n23 --> n13
  n23 --> n15
  n24 --> n13
  n24 --> n4
  n26 --> n11
  n27 --> n14
  n28 --> n4
  n28 --> n7
  n28 --> n9
  n29 --> n15
  n30 --> n17
  n31 --> n12
  n31 --> n13
  n31 --> n15
  n32 --> n2
  n33 --> n16
  n33 --> n17
  n33 --> n3
  n34 --> n13
  n34 --> n15
  n34 --> n27
  n34 --> n3
  n34 --> n30
  n35 --> n12
  n35 --> n3
  n36 --> n24
  n36 --> n29
  n36 --> n4
  n37 --> n28
  n38 --> n26
  n39 --> n20
  n4 --> n1
  n4 --> n18
  n4 --> n19
  n40 --> n21
  n41 --> n22
  n42 --> n23
  n43 --> n24
  n44 --> n25
  n45 --> n27
  n46 --> n29
  n47 --> n30
  n5 --> n1
  n5 --> n18
  n5 --> n19
  n6 --> n18
  n6 --> n19
  n7 --> n19
  n8 --> n18
  n9 --> n10
```
