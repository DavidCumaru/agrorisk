# Explicação local — Cascavel (PR), soja 2021/22

Componente LightGBM do modelo com clima, treinado com todas as safras maduras.

- Taxa base do modelo (média em log): 2.94%
- Taxa prevista com o clima da safra: **16.40%**
- Taxa observada no PSR: **22.95%**

Top 10 contribuições (SHAP na escala log; efeito multiplicativo = exp(SHAP)):

| feature                       |   valor |   shap |   efeito_multiplicativo |
|:------------------------------|--------:|-------:|------------------------:|
| spi3_fim_enchimento           |  -2.277 |  0.558 |                   1.747 |
| rad_media_ciclo_mj_m2         |  23.166 |  0.394 |                   1.482 |
| prec_reprodutivo_anomalia_pct | -69.524 |  0.359 |                   1.431 |
| dias_tmax32_florescimento     |  18.000 |  0.334 |                   1.396 |
| spi1_florescimento            |  -2.436 |  0.296 |                   1.344 |
| log_area_plantada             |  11.541 | -0.219 |                   0.803 |
| tmax_media_florescimento      |  33.222 |  0.203 |                   1.225 |
| max_dias_secos_ciclo          |   8.000 | -0.143 |                   0.867 |
| hist_combinado_taxa_perda     |   0.007 | -0.135 |                   0.873 |
| hist_uf_taxa_perda            |   0.028 |  0.124 |                   1.133 |
