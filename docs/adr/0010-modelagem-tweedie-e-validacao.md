# ADR 0010 — Modelagem: Tweedie ponderado pela exposição, validação temporal e espacial

**Status:** aceito (2026-11-13).

## Contexto
O alvo é a taxa de perda por município × ciclo × safra: entre 37% e 72% das células têm zero,
há cauda longa e o tamanho varia de 1 a centenas de apólices. As safras extremas (soja
2021/22, milho 2ª 2020/21, trigo 2015/16) atingem o Sul inteiro ao mesmo tempo, e os 1.191
municípios compartilham só 182 séries de clima.

## Decisões

1. **Tweedie com link log, peso = IS.**
   - **Por quê:** a Tweedie com 1 < p < 2 é uma Poisson composta com Gamma. Ela tem massa em
     zero e cauda contínua positiva, a assinatura vista na EDA.
   - **Exposição:** com link log e peso = IS, modelar a taxa equivale a modelar a indenização
     com offset log(IS), a formulação padrão de "loss cost" em seguros.
   - **Potência:** p = 1,5, com teste de sensibilidade (1,3 e 1,7).
2. **Alvo maduro.** Só células cuja colheita terminou há 12+ meses do corte do PSR. Em
   safras recentes os sinistros ainda não foram pagos (milho 2ª 2024 e trigo 2025 com 0% de
   indenizadas). Tratar isso como perda baixa ensinaria ao modelo que o passado recente foi
   seguro. É o problema do IBNR (sinistros incorridos e ainda não avisados ou pagos).
3. **Nunca split aleatório.**
   - **Temporal (janela expansível):** cada safra de 2012 a 2023 é prevista só com as safras
     anteriores. É o uso real do modelo, e é o que mede se o modelo antecipa um ano ruim.
   - **Espacial (5 blocos de mesorregião):** regiões inteiras ficam fora do treino. Com
     vizinhos quase duplicados (mesma célula de clima), um split por município
     superestimaria o desempenho.
4. **Duas versões, usos distintos.**
   - **Pré-safra** (só o que se sabe no plantio): decisão de crédito, limite e preço.
   - **Com clima:** mecanismos, cenários e monitoramento durante a safra.
   - O pré-safra não tem como antecipar o choque de uma safra específica, porque esse
     choque é o clima que ainda não aconteceu. O papel dele é ranquear municípios.
5. **Modelos, sempre contra o baseline.**
   - **Baseline:** média histórica do município (com fallback regional).
   - **GLM Tweedie:** interpretável; o clima entra com interação por ciclo, porque a mesma
     chuva tem efeitos opostos na soja e no trigo.
   - **LightGBM Tweedie:** com restrição monotônica crescente nos estressores (calor no
     florescimento, sequência seca, geada), sem as variáveis anuais e com regularização forte.
   - **Conjunto (média GLM + LightGBM):** o GLM extrapola níveis fora do treino (link log)
     e a árvore ranqueia melhor; a média ficou com a menor deviance nas duas versões.
   - **Protocolo:** a validação temporal se divide em seleção (2012–2020), onde se escolhe, e
     teste final (2021–2023), só reportado.
6. **Métricas ponderadas pela IS.**
   - deviance Tweedie (coerente com a perda do modelo);
   - skill frente ao baseline;
   - Gini normalizado e lift do decil superior (capacidade de ranquear);
   - calibração por decil e razão prevista/observada (nível);
   - desempenho nas 6 piores combinações safra × ciclo, escolhidas pelos dados.
7. **Incerteza:** LightGBM quantílico P90 com calibração conformal: um fator multiplicativo
   calibrado no período de seleção e aplicado sem ajuste no teste.
8. **Rastreamento:** MLflow local com backend SQLite. Os campeões de cada versão ficam no
   Model Registry com alias `champion`.

## Resultados (validação temporal; ver `docs/ml/comparacao_modelos.md`)

| Versão | Modelo | Deviance seleção 2012–20 | Deviance teste 2021–23 | Gini teste | Razão prev/obs teste |
|---|---|---|---|---|---|
| — | baseline (credibilidade) | 2.48 | 1.77 | -0.21 | 0.65 |
| pré-safra | **conjunto** (campeão) | 0.66 | 1.53 | -0.14 | 0.47 |
| com clima | **conjunto** (campeão) | 0.56 | 0.61 | 0.66 | 0.86 |

**Leitura**
- O modelo com clima generaliza para safras não vistas: a deviance da seleção se mantém no
  teste. Na seca de 2021/22, o conjunto previu ~64% da perda da soja.
- O modelo pré-safra não ranqueia em 2021–23 (Gini negativo). A seca atingiu os municípios
  historicamente seguros tanto quanto os arriscados; o risco é sistêmico. Na Fase 5, a
  decisão de crédito deve vir do modelo com clima rodado sobre cenários, não do pré-safra puro.
- A geada continua invisível na grade de clima: as safras de milho 2ª com geada ficam com 9%
  a 26% da perda prevista.
- P90: o quantílico cru cobre ~75%; com o fator conformal ×2,0 (calibrado na seleção), a
  cobertura no teste é 91,7%.

## O que mudou depois da primeira rodada (registrado por transparência)
A primeira rodada ainda não separava seleção e teste, e revelou três problemas de método.
As correções atacam erros de método (não são ajustes ao resultado), e a única escolha de
configuração (regularização e remoção das variáveis anuais) foi comparada só no período de
seleção. **Ressalva honesta:** os números de 2021–2023 já tinham aparecido na primeira
rodada, então o teste final não é estritamente "cego". O teste realmente fora da amostra
será a safra 2024/25, quando os sinistros dela estiverem maduros.
1. **Baseline sem credibilidade previa zero** para municípios sem sinistro passado
   (deviance de 212). Passou a misturar o histórico municipal com o regional (Bühlmann).
2. **GLM explodia em regiões novas** (razão prev/obs de 1.473 na validação espacial).
   Ganhou winsorização das features (percentis 1–99 do treino).
3. **O LightGBM memorizava anos pelo ONI** (um valor por safra) e subestimava o nível. Saíram
   as variáveis anuais das árvores e entrou regularização forte (deviance na seleção:
   1,11 → 0,65). Como árvores não extrapolam, o campeão é a média GLM + LightGBM.

## Consequências
- (+) As métricas respondem às perguntas do negócio: ranquear (Gini), acertar o nível
  (razão prev/obs) e não ser pego de surpresa num ano extremo (safras extremas).
- (−) Hiperparâmetros fixos e conservadores, sem otimização. Tuning exigiria uma camada a
  mais de validação temporal, e com 18 safras o risco de sobreajuste à validação é real.
- (−) Com 18 safras e poucas extremas, toda métrica de safra extrema tem incerteza alta.
