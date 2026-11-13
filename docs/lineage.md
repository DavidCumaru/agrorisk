# Lineage do AgroRisk

> Gerado por `scripts/gerar_docs_gold.py` a partir do `manifest.json` do dbt.
> Não edite à mão.
> A versão navegável (com SQL, testes e colunas) é o `dbt docs`: o CI publica o HTML
> estático como artefato `dbt-docs` em cada execução; localmente, `dbt docs serve`.

55 nós: fontes Bronze, seeds, modelos Silver/Gold e consumidores.

```mermaid
flowchart LR
  subgraph bronze["Bronze (Parquet)"]
    direction TB
    n43["clima_power_diario"]
    n44["enso_oni"]
    n45["ibge_bioma"]
    n46["ibge_malha_municipios"]
    n47["ibge_municipios"]
    n48["ipca_sgs_433"]
    n49["mdcr_custeio_municipio_produto"]
    n50["mdcr_custeio_uf_produto"]
    n51["pam_producao"]
    n52["psr_apolices"]
    n54["score_simulacao"]
    n53["zarc_tabua_risco"]
  end
  subgraph seed["Seeds (regras de negócio)"]
    direction TB
    n37["seed_calendario_safra"]
    n38["seed_cenario"]
    n39["seed_ciclo"]
    n40["seed_cultura_depara"]
    n41["seed_fenologia"]
    n42["seed_uf"]
  end
  subgraph silver["Silver"]
    direction TB
    n11["int_clima__mensal"]
    n12["int_clima__spi_mensal"]
    n13["int_enso__fases"]
    n14["int_fenologia__janelas"]
    n15["int_mdcr__custeio_escopo"]
    n16["int_pam__estrutura_safra"]
    n17["int_psr__apolices_escopo"]
    n18["int_psr__historico_safra"]
    n21["int_zarc__plantio_referencia"]
    n26["stg_ibge__bioma"]
    n27["stg_ibge__malha_municipios"]
    n28["stg_ibge__municipios"]
    n29["stg_ipca__mensal"]
    n30["stg_mdcr__custeio_municipio"]
    n31["stg_mdcr__custeio_uf"]
    n32["stg_noaa__oni"]
    n33["stg_pam__producao"]
    n34["stg_power__clima_diario"]
    n35["stg_psr__apolices"]
    n36["stg_zarc__janelas_plantio"]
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
    n9["fct_score_risco"]
    n10["fct_score_simulacao"]
    n19["int_score__cenario_anos"]
    n20["int_score__exposicao_ciclo"]
    n22["mart_exposicao_risco"]
    n23["mart_features_risco"]
    n24["mart_risco_agregado"]
    n25["mart_risco_cenarios"]
  end
  subgraph exposure["Consumidores"]
    direction TB
    n0["Modelo de taxa de perda (pré-safra e com clima observado)"]
    n1["Painel de exposição ao risco climático"]
  end
  n10 --> n24
  n10 --> n9
  n11 --> n12
  n12 --> n7
  n13 --> n5
  n13 --> n7
  n14 --> n16
  n14 --> n7
  n15 --> n5
  n15 --> n8
  n16 --> n23
  n17 --> n18
  n17 --> n5
  n17 --> n6
  n18 --> n23
  n19 --> n24
  n19 --> n9
  n2 --> n0
  n2 --> n19
  n2 --> n25
  n20 --> n10
  n21 --> n14
  n22 --> n1
  n23 --> n0
  n26 --> n4
  n27 --> n4
  n28 --> n18
  n28 --> n20
  n28 --> n21
  n28 --> n4
  n29 --> n15
  n29 --> n17
  n30 --> n15
  n30 --> n4
  n32 --> n13
  n33 --> n16
  n33 --> n20
  n34 --> n11
  n34 --> n4
  n34 --> n7
  n35 --> n17
  n36 --> n21
  n37 --> n14
  n37 --> n15
  n37 --> n17
  n38 --> n2
  n39 --> n18
  n39 --> n21
  n39 --> n3
  n4 --> n1
  n4 --> n10
  n4 --> n22
  n4 --> n23
  n4 --> n25
  n40 --> n15
  n40 --> n17
  n40 --> n3
  n40 --> n33
  n40 --> n36
  n41 --> n14
  n41 --> n3
  n42 --> n30
  n42 --> n35
  n42 --> n4
  n43 --> n34
  n44 --> n32
  n45 --> n26
  n46 --> n27
  n47 --> n28
  n48 --> n29
  n49 --> n30
  n5 --> n1
  n5 --> n22
  n5 --> n23
  n50 --> n31
  n51 --> n33
  n52 --> n35
  n53 --> n36
  n54 --> n10
  n54 --> n19
  n6 --> n22
  n6 --> n23
  n7 --> n23
  n8 --> n20
  n8 --> n22
  n9 --> n24
  n9 --> n25
```
