# ADR 0009 — Gold: star schema com dimensões conformadas e dois marts por consumidor

**Status:** aceito (2026-11-13)

## Contexto
A Gold tem dois consumidores com necessidades opostas. O modelo de ML quer uma linha por
unidade de análise, com alvo e features sem vazamento temporal. O BI (Power BI, Qlik,
Streamlit) quer uma tabela larga, estável e com tipos garantidos.

## Decisão

**Fatos e grãos**

| Fato | Grão | Observação |
|---|---|---|
| `fct_apolice_psr` | apólice | inclui as fora do alvo (`flag_apto_alvo`) para reconciliar com a Silver |
| `fct_credito_custeio` | município × cultura × mês | agrega programa, fonte, modalidade e tipo de seguro (sem domínio oficial) |
| `fct_clima_municipio_safra` | município × ciclo × safra | Fase 2 |
| `fct_score_risco` | município × cultura × safra × cenário | **adiado para a Fase 5**: é saída do modelo |

**Dimensões conformadas** (as mesmas chaves em todos os fatos):
- `dim_municipio`: inclui bioma, código SICOR e `celula_clima_id`;
- `dim_cultura`: grão ciclo, com `milho_sem_ciclo` para o crédito;
- `dim_safra`: fase ENSO da primavera;
- `dim_cenario`.

**Marts por consumidor**
- `mart_features_risco` (ML): município × ciclo × safra, com todas as células, inclusive
  sem seguro, porque o scoring precisa delas. `tem_alvo` separa treino de scoring.
- `mart_exposicao_risco` (BI): município × cultura × safra, desnormalizado e com
  **contrato de dados** (`contract.enforced`): uma mudança de tipo quebra o build, não o
  dashboard.

**Regras contra vazamento** (o que o modelo pré-safra pode ver no plantio):
- histórico de perda só de safras anteriores (`rows between unbounded preceding and 1 preceding`);
- PAM só do último ano já publicado: o ano y sai por volta de set/y+1, então o último ano
  disponível é ano(plantio) - 1 se o plantio é de outubro em diante, e - 2 antes disso;
- ONI só da estação que termina antes do plantio (`oni_pre_plantio`);
- penetração do seguro com a área segurada da safra anterior.
Os prefixos `[pre]`, `[real]` e `[alvo]` nas descrições das colunas deixam isso explícito.

**Fase ENSO da safra = estação SON do ano de início.** A primavera é quando o sinal do ENSO
no Sul é mais forte, e cobre o estabelecimento das culturas de verão e a floração e colheita
do trigo. A fase no plantio de cada município continua no fato de clima.

**Governança:**
- teste que lê as colunas do mart no banco e falha se surgir NULL fora das regras declaradas;
- checagem no CI de que toda coluna Gold tem descrição;
- lineage e dicionário gerados do `manifest.json` (`docs/lineage.md`, `docs/dicionario_gold.md`);
- exposures declarando os consumidores.

## Consequências
- (+) Um modelo e um dashboard leem as mesmas definições (dimensões conformadas).
- (+) Ausência de vazamento verificada em casos concretos: o histórico de 2021/22 em Cascavel
  é 0,7% enquanto a própria safra perdeu 23%.
- (−) O DuckDB não faz valer chaves estrangeiras entre tabelas; a integridade fica nos
  testes `relationships` do dbt.
- (−) Milho tem granularidade diferente no crédito (cultura) e no seguro/clima (ciclo).
  O BI trabalha no nível cultura; a alocação do crédito entre os ciclos fica para a Fase 5.
