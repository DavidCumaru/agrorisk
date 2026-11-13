# Comparação de modelos — taxa de perda

> Gerado por `ml/avaliar.py` (run MLflow `ab7276ecd8204d61a487f9cb580a12db`). Não edite à mão.

- **Dados:** 31,392 células município × ciclo × safra com alvo maduro (safras 2006/07 a 2023/24).
- **Alvo:** taxa de perda = Σ indenização / Σ IS, peso = IS, Tweedie p = 1.5.
- **temporal_selecao:** janela expansível, safras 2012–2020, cada uma prevista
  só com as anteriores. **É aqui que o campeão é escolhido.**
- **temporal_teste:** safras 2021–2023 (inclui a seca de 2021/22), mesmo
  protocolo. Só reportado: nenhuma escolha olhou estes números.
- **espacial:** 5 blocos de mesorregiões fora do treino.
- **Métricas ponderadas pela IS.** Deviance: menor é melhor. Skill = 1 − deviance/deviance do
  baseline. Gini: capacidade de ranquear (0 = aleatório). Lift: taxa no decil de maior risco
  previsto ÷ taxa geral. Razão prev/obs: calibração em nível (1 = perfeito).

## Tabela comparativa

| esquema          | versao    | modelo   |   deviance |   skill_deviance_vs_baseline |    gini |   lift_decil_10 |   mae_ponderado |   razao_prev_obs |   deviance_dobra_desvio |
|:-----------------|:----------|:---------|-----------:|-----------------------------:|--------:|----------------:|----------------:|-----------------:|------------------------:|
| temporal_selecao | pre_safra | baseline |     2.4842 |                       0.0000 |  0.3634 |          1.7050 |          0.0663 |           0.7761 |                  5.6753 |
| temporal_selecao | pre_safra | glm      |     0.6928 |                       0.7211 |  0.3469 |          1.9738 |          0.0659 |           0.7348 |                  0.5388 |
| temporal_selecao | pre_safra | lightgbm |     0.8263 |                       0.6674 |  0.5142 |          1.9937 |          0.0588 |           0.4216 |                  0.3328 |
| temporal_selecao | pre_safra | conjunto |     0.6557 |                       0.7361 |  0.4542 |          2.2932 |          0.0611 |           0.5782 |                  0.2544 |
| temporal_selecao | clima     | glm      |     0.6059 |                       0.7561 |  0.6007 |          2.5148 |          0.0578 |           0.6731 |                  0.5452 |
| temporal_selecao | clima     | lightgbm |     0.6496 |                       0.7385 |  0.6636 |          3.1118 |          0.0533 |           0.4160 |                  0.2526 |
| temporal_selecao | clima     | conjunto |     0.5586 |                       0.7751 |  0.6467 |          2.9019 |          0.0544 |           0.5445 |                  0.2789 |
| temporal_teste   | pre_safra | baseline |     1.7743 |                       0.0000 | -0.2103 |          0.6434 |          0.1510 |           0.6548 |                  1.2583 |
| temporal_teste   | pre_safra | glm      |     1.3060 |                       0.2639 | -0.0612 |          0.3481 |          0.1506 |           0.6422 |                  0.7264 |
| temporal_teste   | pre_safra | lightgbm |     2.2879 |                      -0.2895 | -0.1546 |          0.2969 |          0.1332 |           0.3078 |                  1.8318 |
| temporal_teste   | pre_safra | conjunto |     1.5348 |                       0.1349 | -0.1400 |          0.3174 |          0.1403 |           0.4750 |                  1.0523 |
| temporal_teste   | clima     | glm      |     0.5888 |                       0.6682 |  0.6772 |          2.6851 |          0.1465 |           1.3079 |                  0.0337 |
| temporal_teste   | clima     | lightgbm |     0.9566 |                       0.4608 |  0.5321 |          2.2397 |          0.1122 |           0.4090 |                  0.6584 |
| temporal_teste   | clima     | conjunto |     0.6082 |                       0.6572 |  0.6587 |          2.6420 |          0.1148 |           0.8584 |                  0.1633 |
| espacial         | pre_safra | baseline |    26.8605 |                       0.0000 |  0.0993 |          0.8634 |          0.1037 |           0.6941 |                 38.0477 |
| espacial         | pre_safra | glm      |     0.6437 |                       0.9760 |  0.5200 |          2.5929 |          0.0957 |           0.9660 |                  0.1369 |
| espacial         | pre_safra | lightgbm |     0.4499 |                       0.9832 |  0.7801 |          3.6126 |          0.0675 |           0.6604 |                  0.0723 |
| espacial         | pre_safra | conjunto |     0.5267 |                       0.9804 |  0.7008 |          3.4019 |          0.0797 |           0.8132 |                  0.0916 |
| espacial         | clima     | glm      |     0.4124 |                       0.9846 |  0.7983 |          4.3606 |          0.0637 |           0.9456 |                  0.0524 |
| espacial         | clima     | lightgbm |     0.3683 |                       0.9863 |  0.8310 |          3.9024 |          0.0576 |           0.7560 |                  0.0413 |
| espacial         | clima     | conjunto |     0.3585 |                       0.9867 |  0.8368 |          4.3298 |          0.0584 |           0.8508 |                  0.0398 |

## Por ciclo (validação temporal, 2012–2023)

| ciclo          | versao    | modelo   |   deviance |    gini |   lift_decil_10 |   razao_prev_obs |
|:---------------|:----------|:---------|-----------:|--------:|----------------:|-----------------:|
| milho_1a_safra | clima     | conjunto |     0.8423 |  0.5508 |          2.0136 |           0.5730 |
| milho_1a_safra | clima     | glm      |     0.8139 |  0.5458 |          2.0758 |           0.6859 |
| milho_1a_safra | clima     | lightgbm |     1.0856 |  0.5142 |          1.4294 |           0.4602 |
| milho_1a_safra | pre_safra | baseline |     3.2650 |  0.2253 |          1.1533 |           0.6799 |
| milho_1a_safra | pre_safra | conjunto |     1.1533 |  0.2368 |          1.2767 |           0.4595 |
| milho_1a_safra | pre_safra | glm      |     1.1493 |  0.2138 |          1.3939 |           0.5274 |
| milho_1a_safra | pre_safra | lightgbm |     1.3224 |  0.2998 |          1.3157 |           0.3916 |
| milho_2a_safra | clima     | conjunto |     0.7222 |  0.4410 |          1.8038 |           0.5098 |
| milho_2a_safra | clima     | glm      |     0.7482 |  0.3327 |          1.4071 |           0.6304 |
| milho_2a_safra | clima     | lightgbm |     0.7951 |  0.5211 |          2.6614 |           0.3892 |
| milho_2a_safra | pre_safra | baseline |     3.7555 | -0.1244 |          0.9713 |           0.9244 |
| milho_2a_safra | pre_safra | conjunto |     0.8377 |  0.1408 |          1.1879 |           0.5517 |
| milho_2a_safra | pre_safra | glm      |     0.8521 |  0.0743 |          0.8615 |           0.7357 |
| milho_2a_safra | pre_safra | lightgbm |     1.0512 |  0.2699 |          1.6842 |           0.3677 |
| soja           | clima     | conjunto |     0.4966 |  0.8100 |          3.5991 |           0.7672 |
| soja           | clima     | glm      |     0.5033 |  0.8112 |          3.5544 |           1.1867 |
| soja           | clima     | lightgbm |     0.7826 |  0.7502 |          3.4177 |           0.3478 |
| soja           | pre_safra | baseline |     1.5394 |  0.1440 |          0.6270 |           0.5446 |
| soja           | pre_safra | conjunto |     1.1834 |  0.3359 |          1.0465 |           0.3360 |
| soja           | pre_safra | glm      |     0.9931 |  0.3734 |          1.2308 |           0.4296 |
| soja           | pre_safra | lightgbm |     1.8358 |  0.2739 |          0.8039 |           0.2425 |
| trigo          | clima     | conjunto |     0.7231 | -0.0000 |          1.0587 |           1.3534 |
| trigo          | clima     | glm      |     0.7830 | -0.0296 |          0.9832 |           1.7490 |
| trigo          | clima     | lightgbm |     0.7664 |  0.0193 |          1.4012 |           0.9578 |
| trigo          | pre_safra | baseline |     2.5371 |  0.1643 |          1.4555 |           1.4273 |
| trigo          | pre_safra | conjunto |     0.8976 | -0.2294 |          0.1882 |           1.8948 |
| trigo          | pre_safra | glm      |     1.1180 | -0.2772 |          0.2339 |           2.6685 |
| trigo          | pre_safra | lightgbm |     0.8045 | -0.1093 |          0.9574 |           1.1211 |

## Safras extremas (validação temporal)

As 6 combinações safra × ciclo de maior perda observada em 2012–2023, escolhidas pelos dados.
Valores = perda prevista ÷ observada (1 = acertou o nível; 0,2 = previu só 20% da perda).

| safra   | ciclo          | periodo   |   taxa_observada |   baseline_pre_safra |   glm_pre_safra |   lightgbm_pre_safra |   conjunto_pre_safra |   glm_clima |   lightgbm_clima |   conjunto_clima |
|:--------|:---------------|:----------|-----------------:|---------------------:|----------------:|---------------------:|---------------------:|------------:|-----------------:|-----------------:|
| 2020/21 | milho_2a_safra | seleção   |            0.328 |                0.206 |           0.234 |                0.162 |                0.198 |       0.289 |            0.228 |            0.259 |
| 2021/22 | soja           | teste     |            0.298 |                0.120 |           0.172 |                0.076 |                0.124 |       1.075 |            0.199 |            0.637 |
| 2021/22 | milho_1a_safra | teste     |            0.221 |                0.273 |           0.262 |                0.162 |                0.212 |       0.515 |            0.279 |            0.397 |
| 2015/16 | milho_2a_safra | seleção   |            0.185 |                0.172 |           0.044 |                0.145 |                0.095 |       0.056 |            0.117 |            0.086 |
| 2017/18 | milho_2a_safra | seleção   |            0.160 |                0.301 |           0.193 |                0.104 |                0.148 |       0.242 |            0.172 |            0.207 |
| 2015/16 | trigo          | seleção   |            0.146 |                0.638 |           0.125 |                0.305 |                0.215 |       0.548 |            0.252 |            0.400 |

## Sensibilidade da potência Tweedie (LightGBM com clima, período de seleção)

|   tweedie_power |   gini |   mae_ponderado |   deviance_p1.5 |
|----------------:|-------:|----------------:|----------------:|
|          1.3000 | 0.6545 |          0.0534 |          0.6308 |
|          1.5000 | 0.6636 |          0.0533 |          0.6496 |
|          1.7000 | 0.6537 |          0.0536 |          0.7077 |

## Incerteza

Cobertura do limite superior P90 (LightGBM quantílico, versão clima): fração da exposição cuja
taxa observada ficou abaixo do previsto (alvo: 90%).

- Quantílico cru: seleção **78.0%** · teste **75.2%**. Subcobre porque os anos de
  teste trazem choques maiores que os do treino.
- Com calibração conformal: fator **×2.00** calibrado só na seleção e aplicado sem
  ajuste no teste: cobertura no teste **91.7%**. É este P90 calibrado que a Fase 5 usa.

![Calibração](calibracao_decis.png)

![Soja por safra](soja_por_safra.png)
