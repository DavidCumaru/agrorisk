# Dicionário de dados — camada Gold

> Gerado por `scripts/gerar_docs_gold.py` a partir do `manifest.json` e do
> `catalog.json` do dbt. Fonte da verdade: os arquivos `.yml` em `dbt/models/gold/`.

| Modelo | Tipo | Colunas |
|---|---|---|
| [`dim_cenario`](#dim_cenario) | dimensão | 6 |
| [`dim_cultura`](#dim_cultura) | dimensão | 10 |
| [`dim_municipio`](#dim_municipio) | dimensão | 20 |
| [`dim_safra`](#dim_safra) | dimensão | 9 |
| [`fct_apolice_psr`](#fct_apolice_psr) | fato | 33 |
| [`fct_clima_municipio_safra`](#fct_clima_municipio_safra) | fato | 38 |
| [`fct_credito_custeio`](#fct_credito_custeio) | fato | 10 |
| [`fct_score_risco`](#fct_score_risco) | fato | 13 |
| [`fct_score_simulacao`](#fct_score_simulacao) | fato | 18 |
| [`int_score__cenario_anos`](#int_score__cenario_anos) | mart | 3 |
| [`int_score__exposicao_ciclo`](#int_score__exposicao_ciclo) | mart | 9 |
| [`mart_exposicao_risco`](#mart_exposicao_risco) | mart | 24 |
| [`mart_features_risco`](#mart_features_risco) | mart | 64 |
| [`mart_risco_agregado`](#mart_risco_agregado) | mart | 15 |
| [`mart_risco_cenarios`](#mart_risco_cenarios) | mart | 22 |

## dim_cenario

Cenários climáticos da Fase 5. Chave = cenario.

| Coluna | Tipo | Descrição | Testes |
|---|---|---|---|
| `cenario` | VARCHAR | base \| la_nina \| el_nino \| estresse_p95. Chave primária. | not_null, relationships, unique |
| `nm_cenario` | VARCHAR | Nome para relatórios. | — |
| `ordem` | INTEGER | Ordem de exibição. | — |
| `fase_enso_filtro` | VARCHAR | Fase ENSO das safras reamostradas (vazio = todas as safras da normal). | — |
| `quantil` | DOUBLE | Quantil da distribuição simulada (só no cenário de estresse). | — |
| `descricao` | VARCHAR | Definição do cenário. | — |

## dim_cultura

Dimensão cultura no grão de ciclo, incluindo o milho sem ciclo da MDCR. Chave = ciclo.

| Coluna | Tipo | Descrição | Testes |
|---|---|---|---|
| `ciclo` | VARCHAR | soja \| milho_1a_safra \| milho_2a_safra \| trigo \| milho_sem_ciclo. Chave primária. | not_null, relationships, unique |
| `cultura` | VARCHAR | soja \| milho \| trigo. | accepted_values |
| `nm_exibicao` | VARCHAR | Nome para relatórios. | — |
| `estacao` | VARCHAR | verao \| safrinha \| inverno \| verao_e_safrinha. | — |
| `duracao_ciclo_dias` | INTEGER | Duração do ciclo usada nas janelas fenológicas (seed_fenologia). | — |
| `quantil_plantio` | DOUBLE | Posição do plantio de referência na janela de risco 20% do ZARC. | — |
| `nm_cultura_psr` | VARCHAR | Nome da cultura no PSR (NM_CULTURA_GLOBAL). | — |
| `cd_produto_mdcr` | VARCHAR | Código do produto na MDCR (cdProduto). | — |
| `cd_produto_pam` | VARCHAR | Código do produto na PAM/SIDRA (classificação 81). | — |
| `nm_cultura_zarc` | VARCHAR | Nome(s) da cultura no ZARC (muda entre safras, por isso pode haver mais de um). | — |

## dim_municipio

Dimensão município (PR, SC, RS). Grão = município. Chave = cd_municipio_ibge.

| Coluna | Tipo | Descrição | Testes |
|---|---|---|---|
| `cd_municipio_ibge` | VARCHAR | Código IBGE do município (7 dígitos). Chave primária. | not_null, relationships, unique |
| `nm_municipio` | VARCHAR | Nome do município (IBGE). | not_null |
| `uf` | VARCHAR | Sigla da UF. | accepted_values, not_null |
| `uf_nome` | VARCHAR | Nome da UF. | — |
| `uf_codigo_ibge` | VARCHAR | Código IBGE da UF (2 dígitos). | — |
| `cd_mesorregiao` | VARCHAR | Código da mesorregião geográfica (IBGE). Bloco da validação espacial. | not_null |
| `nm_mesorregiao` | VARCHAR | Nome da mesorregião. | — |
| `cd_microrregiao` | VARCHAR | Código da microrregião. | — |
| `nm_microrregiao` | VARCHAR | Nome da microrregião. | — |
| `cd_regiao_intermediaria` | VARCHAR | Código da região geográfica intermediária (IBGE 2017). | — |
| `nm_regiao_intermediaria` | VARCHAR | Nome da região intermediária. | — |
| `cd_regiao_imediata` | VARCHAR | Código da região geográfica imediata (IBGE 2017). | — |
| `nm_regiao_imediata` | VARCHAR | Nome da região imediata. | — |
| `bioma` | VARCHAR | Bioma predominante (maior área) no município, IBGE 2024. No escopo, Mata Atlântica (1.030), Pampa (160) e um enclave de Cerrado (Jaguariaíva, PR). | accepted_values, not_null |
| `ponto_lat` | DOUBLE | Latitude do ponto de consulta do clima (centroide ou ponto interno), graus. | not_null |
| `ponto_lon` | DOUBLE | Longitude do ponto de consulta do clima, graus. | not_null |
| `metodo_ponto` | VARCHAR | centroide \| ponto_interno (centroide fora do polígono). | — |
| `area_km2_aprox` | DOUBLE | Área aproximada do município (km², projeção equiretangular local). | — |
| `celula_clima_id` | BIGINT | Identificador da célula da grade MERRA-2 (NASA POWER). Municípios com o mesmo id têm o mesmo clima. 182 células para 1.191 municípios. | not_null |
| `cd_municipio_sicor` | VARCHAR | Código do município no SICOR/BCB (codCadMu), para cruzar com bases internas de crédito rural. | — |

## dim_safra

Dimensão safra, de 1990/91 até a próxima. Chave = safra_inicio.

| Coluna | Tipo | Descrição | Testes |
|---|---|---|---|
| `safra_inicio` | INTEGER | Ano de início da safra (2021 = 2021/22). Chave primária. | not_null, relationships, unique |
| `ano_safra` | VARCHAR | Rótulo 'aaaa/aa'. | not_null |
| `oni_son` | DOUBLE | ONI da estação set-out-nov do ano de início (primavera). | — |
| `fase_enso_safra` | VARCHAR | Fase ENSO (regra NOAA) na primavera do ano de início. Classifica a safra nos cenários. nao_observada = estação ainda não publicada. | accepted_values, not_null |
| `oni_mjj` | DOUBLE | ONI da estação mai-jun-jul (plantio do trigo). | — |
| `fase_enso_mjj` | VARCHAR | Fase ENSO em mai-jun-jul. | — |
| `na_normal_climatologica` | BOOLEAN | Safra dentro da normal 1991-2020 (usada na climatologia e no cenário base). | — |
| `tem_dado_psr` | BOOLEAN | Safra dentro do intervalo coberto pelo PSR. | — |
| `tem_dado_credito` | BOOLEAN | Safra dentro do intervalo coberto pela MDCR. | — |

## fct_apolice_psr

Fato apólice do PSR no escopo do MVP (PR/SC/RS × soja, milho 1ª/2ª, trigo). Grão = apólice. Valores nominais e em R$ do mês-base do IPCA (sufixo _real). Fonte do alvo da modelagem.

| Coluna | Tipo | Descrição | Testes |
|---|---|---|---|
| `id_proposta` | BIGINT | Identificador da proposta no SISSER. Chave primária. | not_null, unique |
| `cd_municipio_ibge` | VARCHAR | Município da propriedade (FK dim_municipio). NULL quando o geocódigo da fonte é inválido. | relationships |
| `ciclo` | VARCHAR | FK dim_cultura. | not_null, relationships |
| `safra_inicio` | INTEGER | FK dim_safra (regra de ano-safra pela data da proposta). | not_null, relationships |
| `uf` | VARCHAR | UF da propriedade. | — |
| `cultura` | VARCHAR | soja \| milho \| trigo. | — |
| `seguradora` | VARCHAR | Razão social da seguradora. | — |
| `tipo_seguro` | VARCHAR | PRODUTIVIDADE \| CUSTEIO \| ... (NULL em todo 2006-2015, ausente na fonte). | — |
| `dt_proposta` | DATE | Data de contratação da proposta (referência do ano-safra). | — |
| `dt_apolice` | DATE | Data de emissão da apólice. | — |
| `dt_inicio_vigencia` | DATE | Início de vigência (NULL quando a fonte traz data de carga). | — |
| `dt_fim_vigencia` | DATE | Fim de vigência. | — |
| `area_segurada_ha` | DOUBLE | Área segurada (ha). | — |
| `produtividade_estimada` | DOUBLE | Produtividade estimada declarada (unidade da fonte, tipicamente kg/ha). | — |
| `produtividade_segurada` | DOUBLE | Produtividade garantida. | — |
| `nivel_cobertura` | DOUBLE | Fração coberta (0-1]; NULL quando inválida na fonte. | — |
| `taxa_premio` | DOUBLE | Prêmio / IS. | — |
| `vl_importancia_segurada` | DOUBLE | Importância segurada, R$ nominais. | — |
| `vl_premio_liquido` | DOUBLE | Prêmio líquido, R$ nominais. | — |
| `vl_subvencao_federal` | DOUBLE | Subvenção federal ao prêmio, R$ nominais. | — |
| `vl_indenizacao` | DOUBLE | Indenização paga, R$ nominais (0 sem sinistro indenizado). | — |
| `vl_importancia_segurada_real` | DOUBLE | IS em R$ do mês-base do IPCA. | — |
| `vl_premio_liquido_real` | DOUBLE | Prêmio em R$ do mês-base. | — |
| `vl_subvencao_federal_real` | DOUBLE | Subvenção em R$ do mês-base. | — |
| `vl_indenizacao_real` | DOUBLE | Indenização em R$ do mês-base (deflacionada pelo mês da proposta). | — |
| `status_sinistro` | VARCHAR | sem_aviso \| avisado_sem_indenizacao \| indenizado. | accepted_values |
| `evento_preponderante` | VARCHAR | Evento causador do sinistro (SECA, GEADA, GRANIZO...). | — |
| `flag_sinistro_indenizado` | BOOLEAN | Indenização > 0 (definição de sinistro para a frequência). | — |
| `flag_apto_alvo` | BOOLEAN | Entra no alvo (geocódigo válido, IS > 0, indenização <= IS). | not_null |
| `flag_geocodigo_invalido` | BOOLEAN | Geocódigo inválido na fonte. | — |
| `flag_indenizacao_maior_que_is` | BOOLEAN | Indenização maior que a IS (inconsistência da fonte). | — |
| `flag_nivel_cobertura_invalido` | BOOLEAN | Nível de cobertura fora de (0, 1] na fonte. | — |
| `segurado_hash` | VARCHAR | Pseudônimo do segurado (SHA-256 com sal do documento mascarado). | — |

## fct_clima_municipio_safra

Clima de cada safra por município × ciclo, agregado por janela fenológica (plantio de referência do ZARC + fases do seed_fenologia). Grão: município × ciclo × safra. Cobre 1990/91 até a safra corrente; safras em andamento têm flag_ciclo_completo = false. Uso: features do modelo de perda (Fase 4) e reamostragem de cenários ENSO (Fase 5). Limitações: clima num ponto por município (grade MERRA-2 ~50 km; vizinhos podem repetir valores) e data de plantio fixa entre anos (docs/adr/0007, 0008).

| Coluna | Tipo | Descrição | Testes |
|---|---|---|---|
| `cd_municipio_ibge` | VARCHAR | Código IBGE do município (FK dim_municipio). | not_null, relationships |
| `uf` | VARCHAR | Sigla da UF. | accepted_values |
| `ciclo` | VARCHAR | soja \| milho_1a_safra \| milho_2a_safra \| trigo (FK dim_cultura). | accepted_values, not_null, relationships |
| `cultura` | VARCHAR | soja \| milho \| trigo. | — |
| `safra_inicio` | INTEGER | Ano em que a safra começa (2021 = safra 2021/22). FK dim_safra. | not_null, relationships |
| `ano_safra` | VARCHAR | Rótulo 'aaaa/aa' da safra. | — |
| `dt_plantio` | DATE | Data de plantio de referência da safra (mesmo dia/mês em todos os anos). | not_null |
| `origem_plantio` | VARCHAR | De onde veio a data de plantio. zarc_municipio, ou mediana da UF/escopo quando o município não tem zoneamento para o ciclo. | — |
| `dt_inicio_ciclo` | DATE | Início da primeira fase (= dt_plantio). | — |
| `dt_fim_ciclo` | DATE | Fim (exclusivo) da última fase (colheita). | — |
| `dias_esperados` | HUGEINT | Duração do ciclo em dias, segundo o seed_fenologia. | — |
| `dias_observados` | BIGINT | Dias do ciclo com precipitação disponível na fonte. | — |
| `flag_ciclo_completo` | BOOLEAN | true quando todos os dias do ciclo têm dado. Só essas safras entram na climatologia e no treino. | not_null |
| `zarc_decendios_risco20` | BIGINT | [pré-safra] Quantos decêndios têm risco ZARC de 20% no município: largura da janela favorável, um proxy de aptidão climática. 0 = sem zoneamento. | — |
| `oni_pre_plantio` | DOUBLE | [pré-safra] ONI da estação centrada 2 meses antes do plantio (termina no mês anterior ao plantio, já publicada). Sem vazamento de informação futura. | — |
| `fase_enso_pre_plantio` | VARCHAR | [pré-safra] Fase ENSO (regra NOAA) nessa estação: el_nino \| la_nina \| neutro. | — |
| `oni_trimestre_plantio` | DOUBLE | [realizado] ONI da estação centrada no mês do plantio (usa 1 mês após o plantio). | — |
| `fase_enso_plantio` | VARCHAR | [realizado] Fase ENSO da estação centrada no plantio. Base da classificação de cenários. | accepted_values |
| `prec_ciclo_mm` | DOUBLE | [realizado] Precipitação acumulada no ciclo inteiro (mm). | not_null, valor_entre |
| `prec_ciclo_clim_mm` | DOUBLE | Média 1991-2020 de prec_ciclo_mm no mesmo município × ciclo (safras completas). | — |
| `prec_ciclo_anomalia_pct` | DOUBLE | [realizado] (prec_ciclo / climatologia - 1) × 100. Negativo = safra mais seca que o normal. | — |
| `prec_estabelecimento_mm` | DOUBLE | [realizado] Precipitação na fase de estabelecimento (plantio/emergência). | — |
| `prec_reprodutivo_mm` | DOUBLE | [realizado] Precipitação no florescimento + enchimento, o período mais sensível à seca. | — |
| `prec_reprodutivo_anomalia_pct` | DOUBLE | [realizado] Anomalia (%) da precipitação reprodutiva frente à climatologia 1991-2020. | — |
| `prec_colheita_mm` | DOUBLE | [realizado] Precipitação na colheita (excesso causa perda de qualidade e de grãos). | — |
| `prec_colheita_anomalia_pct` | DOUBLE | [realizado] Anomalia (%) da precipitação na colheita. | — |
| `dias_chuva_forte_colheita` | BIGINT | [realizado] Dias com precipitação >= 20 mm na colheita. | — |
| `max_dias_secos_ciclo` | BIGINT | [realizado] Maior sequência de dias consecutivos com chuva < 1 mm no ciclo. | valor_entre |
| `max_dias_secos_reprodutivo` | BIGINT | [realizado] Maior sequência de dias secos (< 1 mm) dentro do florescimento + enchimento. | — |
| `dias_tmax32_florescimento` | BIGINT | [realizado] Dias com Tmax > 32 °C no florescimento (estresse térmico, abortamento de flores). | — |
| `tmax_media_florescimento` | DOUBLE | [realizado] Tmax média no florescimento (°C). | — |
| `dias_geada_reprodutivo` | BIGINT | [realizado] Dias com Tmin do ar <= 2 °C no florescimento + enchimento (proxy de geada; relevante para trigo e milho 2ª safra). | — |
| `dias_geada_ciclo` | BIGINT | [realizado] Dias com Tmin do ar <= 2 °C no ciclo inteiro, inclusive maturação e colheita (geada tardia na safrinha). | — |
| `tmin_minima_ciclo` | DOUBLE | [realizado] Menor Tmin do ciclo (°C). | — |
| `rad_media_ciclo_mj_m2` | DOUBLE | [realizado] Radiação solar média diária no ciclo (MJ/m²/dia). | — |
| `spi1_florescimento` | DOUBLE | [realizado] SPI de 1 mês no mês central do florescimento (< -1 = seco; < -1,5 = muito seco). | valor_entre |
| `spi3_fim_enchimento` | DOUBLE | [realizado] SPI de 3 meses no mês em que termina o enchimento (seca acumulada no período reprodutivo). | valor_entre |
| `safras_na_climatologia` | BIGINT | Número de safras completas de 1991-2020 usadas na climatologia (esperado 30; menos indica série curta). | — |

## fct_credito_custeio

Fato crédito de custeio (MDCR/SICOR). Grão = município × cultura × mês de emissão. Agrega programa, fonte de recurso, modalidade e tipo de seguro.

| Coluna | Tipo | Descrição | Testes |
|---|---|---|---|
| `cd_municipio_ibge` | VARCHAR | FK dim_municipio. | not_null, relationships |
| `cultura` | VARCHAR | soja \| milho \| trigo. | accepted_values |
| `ciclo` | VARCHAR | FK dim_cultura (milho = milho_sem_ciclo). | relationships |
| `dt_mes_emissao` | DATE | Primeiro dia do mês de emissão do crédito. | not_null |
| `uf` | VARCHAR | UF (prefixo do código IBGE). | — |
| `safra_inicio` | INTEGER | FK dim_safra (regra de ano-safra pelo mês de emissão, seed_calendario_safra). | not_null, relationships |
| `vl_custeio` | DOUBLE | Valor contratado, R$ nominais. | valor_entre |
| `vl_custeio_real` | DOUBLE | Valor contratado em R$ do mês-base do IPCA. | — |
| `area_custeio_ha` | DOUBLE | Área financiada (ha). | — |
| `linhas_fonte` | BIGINT | Quantas linhas da MDCR (combinações de programa, fonte, modalidade...) foram somadas. | — |

## fct_score_risco

Saída do modelo por cenário (brief). Grão = município × cultura × safra de referência × cenário. Base/La Niña/El Niño: perda esperada = média da perda anual nos anos do cenário. Estresse P95: perda esperada = P95 da perda anual em todos os anos simulados.

| Coluna | Tipo | Descrição | Testes |
|---|---|---|---|
| `cd_municipio_ibge` | VARCHAR | Município (FK dim_municipio). | relationships |
| `uf` | VARCHAR | UF. | — |
| `cultura` | VARCHAR | soja \| milho \| trigo. | — |
| `safra_referencia` | INTEGER | Safra de referência (FK dim_safra). | relationships |
| `cenario` | VARCHAR | base \| la_nina \| el_nino \| estresse_p95 (FK dim_cenario). | not_null, relationships |
| `anos_clima` | BIGINT | Quantos anos de clima compõem o cenário. | — |
| `exposicao_real` | DOUBLE | Crédito de custeio da cultura na safra de referência (R$ do mês-base). | — |
| `perda_esperada_bruta` | DOUBLE | Perda climática esperada no cenário, sem mitigação por seguro (R$). | not_null, valor_entre |
| `perda_esperada_liquida` | DOUBLE | Perda esperada × (1 − fração mitigada por seguro). | — |
| `perda_p95_bruta` | DOUBLE | P95 da perda anual dentro dos anos do cenário. | — |
| `perda_esperada_p90_modelo` | DOUBLE | Média da perda calculada com o P90 calibrado da taxa (inclui incerteza do modelo). | — |
| `taxa_perda_esperada` | DOUBLE | Perda esperada / exposição; sem crédito, média simples dos ciclos (para mapas). | valor_entre |
| `fracao_mitigada_seguro` | DECIMAL(2,1) | Valor da var fracao_mitigada_seguro usado. | — |

## fct_score_simulacao

Perda simulada por município × ciclo × ano de clima reamostrado (safra de referência). Taxa prevista pelo modelo campeão com clima; perda = exposição × taxa.

| Coluna | Tipo | Descrição | Testes |
|---|---|---|---|
| `cd_municipio_ibge` | VARCHAR | Município. | relationships |
| `ciclo` | VARCHAR | Ciclo da cultura. | — |
| `cultura` | VARCHAR | Cultura. | — |
| `safra_referencia` | INTEGER | Safra cuja exposição e features pré-plantio são usadas. | — |
| `safra_clima` | INTEGER | Safra histórica cujo clima é reamostrado. | — |
| `fase_enso_clima` | VARCHAR | Fase ENSO da primavera da safra de clima. | — |
| `taxa_perda_prevista` | DOUBLE | Taxa de perda prevista com o clima de safra_clima. | not_null, valor_entre |
| `taxa_perda_p90` | DOUBLE | P90 calibrado (conformal) da taxa, limitado a 100%. | valor_entre |
| `modelo` | VARCHAR | Modelo e versão do registro (nome@vN). | — |
| `modelo_p90` | VARCHAR | Modelo P90 e versão. | — |
| `dt_score` | TIMESTAMP | Momento do scoring. | — |
| `uf` | VARCHAR | UF. | — |
| `exposicao_real` | DOUBLE | Exposição do ciclo (0 = sem crédito). | — |
| `origem_alocacao` | VARCHAR | Origem da alocação da exposição. | — |
| `perda_bruta` | DOUBLE | Exposição × taxa prevista. | valor_entre |
| `perda_liquida` | DOUBLE | Perda bruta × (1 − fração mitigada por seguro). | — |
| `perda_p90` | DOUBLE | Exposição × P90 calibrado da taxa. | — |
| `fracao_mitigada_seguro` | DECIMAL(2,1) | Valor da var fracao_mitigada_seguro usado. | — |

## int_score__cenario_anos

Anos de clima de cada cenário (base = 1991-2020; La Niña/El Niño = safras da fase; estresse = todas).

| Coluna | Tipo | Descrição | Testes |
|---|---|---|---|
| `cenario` | VARCHAR | FK dim_cenario. | relationships |
| `safra_clima` | INTEGER | Safra cujo clima é reamostrado. | — |
| `fase_enso_clima` | VARCHAR | Fase ENSO da primavera dessa safra. | — |

## int_score__exposicao_ciclo

Exposição de crédito de custeio da safra de referência por município × ciclo. O milho é dividido entre 1ª e 2ª safra pela área plantada de cada ciclo na PAM.

| Coluna | Tipo | Descrição | Testes |
|---|---|---|---|
| `cd_municipio_ibge` | VARCHAR | Município (FK dim_municipio). | — |
| `uf` | VARCHAR | UF. | — |
| `cultura` | VARCHAR | soja \| milho \| trigo. | — |
| `ciclo` | VARCHAR | Ciclo que recebe a exposição. | — |
| `safra_referencia` | INTEGER | Safra de referência (var safra_referencia). | — |
| `participacao_ciclo` | DOUBLE | Fração do crédito da cultura atribuída ao ciclo (1 para soja e trigo). | valor_entre |
| `origem_alocacao` | VARCHAR | cultura_sem_ciclo \| pam_municipio \| pam_uf \| sem_milho_na_pam. | — |
| `custeio_real` | DOUBLE | Crédito da cultura no município, R$ do mês-base. | — |
| `exposicao_real` | DOUBLE | Crédito atribuído ao ciclo (custeio_real × participacao_ciclo). | — |

## mart_exposicao_risco

Base de BI (Power BI, Qlik, Streamlit). Grão = município × cultura × safra. Exposição de crédito de custeio (MDCR), seguro subvencionado (PSR) e atributos do município numa tabela larga. Milho no nível cultura (o crédito não separa os ciclos). Valores em R$ do mês-base do IPCA. A perda esperada por cenário entra na Fase 5.

**Contrato de dados aplicado** (tipos verificados no build).

| Coluna | Tipo | Descrição | Testes |
|---|---|---|---|
| `cd_municipio_ibge` | VARCHAR | Código IBGE do município. | — |
| `nm_municipio` | VARCHAR | Nome do município. | — |
| `uf` | VARCHAR | UF. | — |
| `nm_mesorregiao` | VARCHAR | Mesorregião. | — |
| `bioma` | VARCHAR | Bioma predominante. | — |
| `ponto_lat` | DOUBLE | Latitude (para mapas). | — |
| `ponto_lon` | DOUBLE | Longitude (para mapas). | — |
| `cultura` | VARCHAR | soja \| milho \| trigo. | — |
| `safra_inicio` | INTEGER | Ano de início da safra. | — |
| `ano_safra` | VARCHAR | Rótulo 'aaaa/aa'. | — |
| `fase_enso_safra` | VARCHAR | Fase ENSO da primavera da safra. | — |
| `custeio_real` | DOUBLE | Crédito de custeio contratado (exposição), R$ do mês-base. 0 = sem crédito. | — |
| `area_custeio_ha` | DOUBLE | Área financiada (ha). | — |
| `apolices` | BIGINT | Apólices aptas do PSR. | — |
| `area_segurada_ha` | DOUBLE | Área segurada no PSR (ha). | — |
| `is_real` | DOUBLE | Importância segurada, R$ do mês-base. | — |
| `premio_real` | DOUBLE | Prêmio líquido, R$ do mês-base. | — |
| `subvencao_real` | DOUBLE | Subvenção federal, R$ do mês-base. | — |
| `indenizacao_real` | DOUBLE | Indenizações, R$ do mês-base. | — |
| `taxa_perda_observada` | DOUBLE | Σ indenização / Σ IS (valores nominais). NULL sem seguro. | — |
| `sinistralidade` | DOUBLE | Indenização / prêmio (visão da seguradora). NULL sem seguro. | — |
| `razao_is_custeio` | DOUBLE | IS / custeio. Ordem de grandeza da proteção do seguro sobre a exposição (não é penetração exata). | — |
| `tem_credito` | BOOLEAN | Há crédito de custeio na célula. | — |
| `tem_seguro` | BOOLEAN | Há apólices aptas na célula. | — |

## mart_features_risco

Base de modelagem da Fase 4. Grão = município × ciclo × safra (2006/07 até a última safra com clima completo), para os 1.191 municípios e 4 ciclos. tem_alvo marca as células com apólices aptas (treino/validação); as demais servem ao scoring. Blocos de colunas: [pre] conhecido no plantio (histórico só de safras anteriores, PAM já publicada, ZARC, ONI pré-plantio), [real] clima realizado, [alvo] taxa de perda e o peso (IS). NULLs permitidos estão listados no teste assert_mart_features_sem_nulos_inesperados.

| Coluna | Tipo | Descrição | Testes |
|---|---|---|---|
| `cd_municipio_ibge` | VARCHAR | Município (FK dim_municipio). | relationships |
| `ciclo` | VARCHAR | Ciclo da cultura (FK dim_cultura). | relationships |
| `cultura` | VARCHAR | soja \| milho \| trigo. | — |
| `safra_inicio` | INTEGER | Ano de início da safra (FK dim_safra). Chave da validação temporal. | — |
| `ano_safra` | VARCHAR | Rótulo 'aaaa/aa'. | — |
| `uf` | VARCHAR | UF. | — |
| `cd_mesorregiao` | VARCHAR | Mesorregião, o bloco da validação espacial. | — |
| `nm_mesorregiao` | VARCHAR | Nome da mesorregião. | — |
| `bioma` | VARCHAR | Bioma predominante (Mata Atlântica \| Pampa \| Cerrado). | — |
| `celula_clima_id` | BIGINT | Célula da grade de clima (municípios com o mesmo id têm o mesmo clima). | — |
| `tem_alvo` | BOOLEAN | [alvo] A célula tem apólices aptas do PSR. | — |
| `dt_fim_ciclo` | DATE | [alvo] Fim da janela de colheita da safra (referência de maturidade). | — |
| `dt_corte_psr` | DATE | [alvo] Data de corte da base do PSR (última apólice emitida). | — |
| `flag_alvo_maduro` | BOOLEAN | [alvo] Tem alvo E a colheita terminou ao menos 12 meses antes do corte do PSR. Só estas células entram no treino/validação: em safras recentes os sinistros ainda não foram pagos (ex.: milho 2ª 2024 e trigo 2025 com 0% de indenizadas). | not_null |
| `apolices` | BIGINT | [alvo] Número de apólices aptas na célula. | — |
| `is_total` | DOUBLE | [alvo] Soma da importância segurada (R$ nominais). Peso/exposição do modelo Tweedie. | valor_entre |
| `is_total_real` | DOUBLE | [alvo] IS em R$ do mês-base do IPCA. | — |
| `indenizacao` | DOUBLE | [alvo] Soma das indenizações (R$ nominais). | — |
| `indenizacao_real` | DOUBLE | [alvo] Indenizações em R$ do mês-base. | — |
| `taxa_perda` | DOUBLE | [alvo] Taxa de perda (loss cost) = Σ indenização / Σ IS. ALVO PRINCIPAL. | valor_entre |
| `frequencia` | DOUBLE | [alvo] Apólices indenizadas / apólices. | valor_entre |
| `severidade` | DOUBLE | [alvo] Σ indenização / Σ IS das apólices indenizadas (0 sem sinistro). | valor_entre |
| `area_km2_aprox` | DOUBLE | [pre] Área aproximada do município (km²). | — |
| `zarc_decendios_risco20` | BIGINT | [pre] Largura da janela de risco 20% do ZARC (decêndios): aptidão climática. | — |
| `origem_plantio` | VARCHAR | [pre] Origem da data de plantio de referência (zarc_municipio, mediana_uf, mediana_escopo). | — |
| `oni_pre_plantio` | DOUBLE | [pre] ONI da estação que termina no mês anterior ao plantio. | — |
| `fase_enso_pre_plantio` | VARCHAR | [pre] Fase ENSO nessa estação. | — |
| `hist_mun_taxa_perda` | DOUBLE | [pre] Taxa de perda do município × ciclo em todas as safras ANTERIORES. É o baseline da Fase 4. NULL = sem histórico. | valor_entre |
| `hist_mun_frequencia` | DOUBLE | [pre] Frequência de sinistro do município × ciclo nas safras anteriores. | — |
| `hist_mun_is` | DOUBLE | [pre] IS acumulada nas safras anteriores (credibilidade do histórico). | — |
| `hist_mun_apolices` | HUGEINT | [pre] Apólices acumuladas nas safras anteriores. | — |
| `hist_mun_safras_com_apolice` | HUGEINT | [pre] Safras anteriores com pelo menos uma apólice. | — |
| `hist_meso_taxa_perda` | DOUBLE | [pre] Taxa de perda histórica da mesorregião × ciclo (safras anteriores). | — |
| `hist_uf_taxa_perda` | DOUBLE | [pre] Taxa de perda histórica da UF × ciclo (safras anteriores). | — |
| `area_segurada_safra_anterior_ha` | DOUBLE | [pre] Área segurada no PSR na safra anterior (ha). | — |
| `penetracao_seguro_area` | DOUBLE | [pre] Área segurada na safra anterior / área plantada no último ano publicado da PAM. Pode passar de 1 (PAM e PSR medem coisas diferentes). | — |
| `ultimo_ano_pam` | BIGINT | [pre] Último ano da PAM publicado na data de plantio (a PAM de y sai por volta de set/y+1). | — |
| `pam_anos_com_producao` | BIGINT | [pre] Anos com rendimento informado na janela de 10 anos. | — |
| `rend_media_10a_kg_ha` | DOUBLE | [pre] Rendimento médio dos últimos 10 anos publicados (kg/ha). | — |
| `rend_tendencia_kg_ha_ano` | DOUBLE | [pre] Inclinação da tendência do rendimento (kg/ha por ano): ganho tecnológico. | — |
| `rend_cv_residual_10a` | DOUBLE | [pre] Volatilidade do rendimento em torno da tendência (erro-padrão dos resíduos / média). Exige pelo menos 5 anos. | — |
| `rend_ultimo_ano_kg_ha` | DOUBLE | [pre] Rendimento no último ano publicado. | — |
| `area_plantada_ultimo_ano_ha` | DOUBLE | [pre] Área plantada no último ano publicado (0 = cultura ausente). | — |
| `fase_enso_safra` | VARCHAR | [real] Fase ENSO da primavera da safra (dim_safra). Usada para classificar cenários. | — |
| `oni_trimestre_plantio` | DOUBLE | [real] ONI da estação centrada no plantio. | — |
| `fase_enso_plantio` | VARCHAR | [real] Fase ENSO da estação centrada no plantio. | — |
| `prec_ciclo_mm` | DOUBLE | [real] Chuva acumulada no ciclo (mm). | — |
| `prec_ciclo_anomalia_pct` | DOUBLE | [real] Anomalia (%) da chuva do ciclo frente à climatologia 1991-2020. | — |
| `prec_estabelecimento_mm` | DOUBLE | [real] Chuva na fase de estabelecimento (mm). | — |
| `prec_reprodutivo_mm` | DOUBLE | [real] Chuva no florescimento + enchimento (mm). | — |
| `prec_reprodutivo_anomalia_pct` | DOUBLE | [real] Anomalia (%) da chuva reprodutiva. | — |
| `prec_colheita_mm` | DOUBLE | [real] Chuva na colheita (mm). | — |
| `prec_colheita_anomalia_pct` | DOUBLE | [real] Anomalia (%) da chuva na colheita. | — |
| `dias_chuva_forte_colheita` | BIGINT | [real] Dias >= 20 mm na colheita. | — |
| `max_dias_secos_ciclo` | BIGINT | [real] Maior sequência de dias secos (< 1 mm) no ciclo. | — |
| `max_dias_secos_reprodutivo` | BIGINT | [real] Maior sequência de dias secos no período reprodutivo. | — |
| `dias_tmax32_florescimento` | BIGINT | [real] Dias com Tmax > 32 °C no florescimento. | — |
| `tmax_media_florescimento` | DOUBLE | [real] Tmax média no florescimento (°C). | — |
| `dias_geada_reprodutivo` | BIGINT | [real] Dias com Tmin <= 2 °C no período reprodutivo (proxy fraco de geada na grade de ~55 km). | — |
| `dias_geada_ciclo` | BIGINT | [real] Dias com Tmin <= 2 °C no ciclo inteiro. | — |
| `tmin_minima_ciclo` | DOUBLE | [real] Menor Tmin do ciclo (°C). | — |
| `rad_media_ciclo_mj_m2` | DOUBLE | [real] Radiação média diária no ciclo (MJ/m²/dia). | — |
| `spi1_florescimento` | DOUBLE | [real] SPI de 1 mês no mês central do florescimento. | — |
| `spi3_fim_enchimento` | DOUBLE | [real] SPI de 3 meses no fim do enchimento. | — |

## mart_risco_agregado

Risco agregado da carteira por cenário × nível (PR, SC, RS, SUL) × cultura (ou todas). O P95 agregado é calculado sobre a soma ano a ano (diversificação), não somando P95.

| Coluna | Tipo | Descrição | Testes |
|---|---|---|---|
| `cenario` | VARCHAR | Cenário. | — |
| `nivel` | VARCHAR | PR \| SC \| RS \| SUL. | accepted_values |
| `cultura` | VARCHAR | soja \| milho \| trigo \| todas. | — |
| `anos_clima` | BIGINT | Anos de clima no cenário. | — |
| `municipios_com_credito` | BIGINT | Municípios com exposição no nível × cultura. | — |
| `exposicao_real` | DOUBLE | Exposição total (R$ do mês-base). | — |
| `perda_esperada_bruta` | DOUBLE | Perda esperada agregada (média; no estresse, P95 da perda agregada). | — |
| `perda_esperada_liquida` | DOUBLE | Perda esperada líquida de seguro. | — |
| `taxa_perda_esperada` | DOUBLE | Perda esperada / exposição. | — |
| `perda_p95_diversificada` | DOUBLE | P95 da perda agregada ano a ano. | — |
| `soma_p95_municipal` | DOUBLE | Soma dos P95 municipais (sem diversificação). | — |
| `beneficio_diversificacao` | DOUBLE | 1 − P95 diversificado / soma dos P95 municipais. | — |
| `concentracao_top10` | DOUBLE | Fração da perda esperada nos 10% de municípios com maior perda esperada. | valor_entre |
| `safra_referencia` | INTEGER | Safra de referência. | — |
| `fracao_mitigada_seguro` | DECIMAL(2,1) | Fração mitigada por seguro usada. | — |

## mart_risco_cenarios

Base de BI e mapas dos cenários. Grão = município × cultura × cenário, com atributos do município, variação frente ao cenário base e ranking de perda esperada.

| Coluna | Tipo | Descrição | Testes |
|---|---|---|---|
| `cd_municipio_ibge` | VARCHAR | Município. | — |
| `nm_municipio` | VARCHAR | Nome do município. | — |
| `uf` | VARCHAR | UF. | — |
| `nm_mesorregiao` | VARCHAR | Mesorregião. | — |
| `bioma` | VARCHAR | Bioma predominante. | — |
| `ponto_lat` | DOUBLE | Latitude (mapas). | — |
| `ponto_lon` | DOUBLE | Longitude (mapas). | — |
| `cultura` | VARCHAR | Cultura. | — |
| `safra_referencia` | INTEGER | Safra de referência. | — |
| `cenario` | VARCHAR | Cenário. | — |
| `nm_cenario` | VARCHAR | Nome do cenário. | — |
| `ordem_cenario` | INTEGER | Ordem de exibição. | — |
| `anos_clima` | BIGINT | Anos de clima no cenário. | — |
| `exposicao_real` | DOUBLE | Exposição (R$). | — |
| `taxa_perda_esperada` | DOUBLE | Taxa de perda esperada no cenário. | — |
| `perda_esperada_bruta` | DOUBLE | Perda esperada bruta (R$). | — |
| `perda_esperada_liquida` | DOUBLE | Perda esperada líquida de seguro (R$). | — |
| `perda_p95_bruta` | DOUBLE | P95 da perda dentro do cenário (R$). | — |
| `perda_esperada_p90_modelo` | DOUBLE | Perda esperada com o P90 calibrado da taxa (R$). | — |
| `variacao_vs_base` | DOUBLE | Perda esperada do cenário / perda do cenário base − 1. | — |
| `ranking_perda` | BIGINT | Posição do município (com crédito) no ranking de perda esperada do cenário × cultura. | — |
| `fracao_mitigada_seguro` | DECIMAL(2,1) | Fração mitigada por seguro usada. | — |
