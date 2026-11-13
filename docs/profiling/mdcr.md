# Inspeção MDCR / CusteioMunicipioProduto — 2026-11-13 12:34

Partição completa: 51900 linhas, filtro OData: `cdEstado eq '19' and AnoEmissao eq '2023'` (sem $skip; menor que o $top de 200000, logo não truncada).

## Perfil de colunas

| coluna | preenchido | nulo | vazio | '-' | distintos~ | num. BR | data BR | len máx | top valores |
|---|---|---|---|---|---|---|---|---|---|
| Municipio | 100.0% | 0.0% | 0.0% | 0.0% | 387 | 0.0% | 0.0% | 27 | `TOLEDO` (467); `CASCAVEL` (453); `MARECHAL CÂNDIDO RONDON` (425); `CASTRO` (399); `GUARAPUAVA` (393) |
| nomeProduto | 100.0% | 0.0% | 0.0% | 0.0% | 97 | 0.0% | 0.0% | 90 | `"SOJA"` (14437); `"BOVINOS"` (11349); `"MILHO"` (10328); `"TRIGO"` (5589); `"FEIJÃO"` (2381) |
| MesEmissao | 100.0% | 0.0% | 0.0% | 0.0% | 12 | 100.0% | 0.0% | 2 | `08` (6492); `07` (5572); `09` (4830); `10` (4780); `05` (4631) |
| AnoEmissao | 100.0% | 0.0% | 0.0% | 0.0% | 1 | 100.0% | 0.0% | 4 | `2023` (51900) |
| cdPrograma | 100.0% | 0.0% | 0.0% | 0.0% | 4 | 100.0% | 0.0% | 4 | `0001` (21571); `0050` (18498); `0999` (11824); `0070` (7) |
| cdSubPrograma | 100.0% | 0.0% | 0.0% | 0.0% | 6 | 100.0% | 0.0% | 2 | `0` (30322); `1` (21546); `54` (16); `10` (7); `7` (6) |
| cdFonteRecurso | 100.0% | 0.0% | 0.0% | 0.0% | 13 | 100.0% | 0.0% | 4 | `0201` (21335); `0300` (10205); `0430` (7147); `0505` (4450); `0303` (3110) |
| cdTipoSeguro | 100.0% | 0.0% | 0.0% | 0.0% | 4 | 100.0% | 0.0% | 1 | `9` (17791); `2` (12826); `3` (12680); `1` (8603) |
| cdEstado | 100.0% | 0.0% | 0.0% | 0.0% | 1 | 100.0% | 0.0% | 2 | `19` (51900) |
| VlCusteio | 100.0% | 0.0% | 0.0% | 0.0% | 39974 | 100.0% | 0.0% | 11 | `100000` (227); `50000` (168); `200000` (167); `150000` (149); `500000` (144) |
| cdProduto | 100.0% | 0.0% | 0.0% | 0.0% | 99 | 100.0% | 0.0% | 4 | `6720` (14437); `1300` (11349); `5080` (10328); `7100` (5589); `3560` (2381) |
| codCadMu | 100.0% | 0.0% | 0.0% | 0.0% | 302 | 100.0% | 0.0% | 5 | `30472` (467); `18975` (453); `19871` (425); `32425` (399); `31701` (393) |
| Atividade | 100.0% | 0.0% | 0.0% | 0.0% | 2 | 100.0% | 0.0% | 1 | `1` (38218); `2` (13682) |
| cdModalidade | 100.0% | 0.0% | 0.0% | 0.0% | 15 | 100.0% | 0.0% | 2 | `01` (38083); `37` (6636); `31` (5217); `60` (696); `39` (497) |
| codIbge | 100.0% | 0.0% | 0.0% | 0.0% | 434 | 100.0% | 0.0% | 7 | `4127700` (467); `4104808` (453); `4114609` (425); `4104907` (399); `4109401` (393) |
| AreaCusteio | 100.0% | 0.0% | 0.0% | 0.0% | 20118 | 100.0% | 0.0% | 7 | `1` (172); `0` (164); `4,84` (108); `2,42` (100); `2` (100) |

## Período coberto

| AnoEmissao | n |
|---|---|
| 2023 | 51900 |

## Grão: as 14 dimensões identificam a linha?

| linhas | chaves_distintas |
|---|---|
| 51900 | 51900 |

## Produtos (nomeProduto x cdProduto), top 30 por valor

| nomeProduto | cdProduto | Atividade | n | vl_mi |
|---|---|---|---|---|
| "SOJA" | 6720 | 1 | 14437 | 10337.17 |
| "MILHO" | 5080 | 1 | 10328 | 4668.23 |
| "BOVINOS" | 1300 | 2 | 11349 | 3721.97 |
| "TRIGO" | 7100 | 1 | 5589 | 2116.46 |
| "AQUISIÇÃO DE INSUMOS PARA FORNECIMENTO AOS COOPERADOS" | 0841 | 1 | 103 | 1934.04 |
| "FEIJÃO" | 3560 | 1 | 2381 | 634.04 |
| "SUÍNOS" | 6760 | 2 | 541 | 400.22 |
| "MANDIOCA (AIPIM, MACAXEIRA)" | 4760 | 1 | 1010 | 300.25 |
| "PEIXE" | 5830 | 2 | 694 | 299.24 |
| "GALINÁCEOS" | 3830 | 2 | 471 | 290.43 |
| "BATATA-INGLESA" | 1220 | 1 | 230 | 243.09 |
| "CEVADA" | 2320 | 1 | 217 | 127.31 |
| "LARANJA" | 4140 | 1 | 181 | 87.93 |
| "CAPITAL DE GIRO" | 1900 | 1 | 4 | 77.0 |
| "CANA-DE-AÇUCAR" | 1840 | 1 | 177 | 72.1 |
| "TOMATE" | 6940 | 1 | 504 | 54.3 |
| "AVES" | 1020 | 2 | 335 | 53.02 |
| "CAFÉ" | 1580 | 1 | 316 | 49.09 |
| "CEBOLA" | 2200 | 1 | 126 | 41.78 |
| "AVEIA" | 1000 | 1 | 271 | 36.91 |
| "ARROZ" | 0900 | 1 | 42 | 36.3 |
| "AQUISIÇÃO DE INSUMOS PARA FORNECIMENTO AOS COOPERADOS" | 0841 | 2 | 12 | 35.47 |
| "SORGO" | 6740 | 1 | 224 | 27.49 |
| "ERVA-MATE" | 3380 | 1 | 215 | 27.15 |
| "COGUMELO" | 2680 | 1 | 27 | 24.67 |
| "FUMO" | 3680 | 1 | 158 | 19.14 |
| "MORANGO" | 5120 | 1 | 193 | 13.39 |
| "AZEVEM" | 1120 | 1 | 19 | 12.39 |
| "MAÇÃ" | 4620 | 1 | 38 | 12.23 |
| "PINUS" | 5985 | 1 | 11 | 11.8 |

## Soja / milho / trigo: grafias e códigos

| nomeProduto | cdProduto | n |
|---|---|---|
| "SOJA" | 6720 | 14437 |
| "MILHO" | 5080 | 10328 |
| "TRIGO" | 7100 | 5589 |
| "MILHO SILAGEM" | 5081 | 6 |

## Soja / milho / trigo: mês de emissão (define o ano-safra do crédito)

| MesEmissao | soja_mi | milho_mi | trigo_mi |
|---|---|---|---|
| 01 | 29.9 | 763.4 | 297.2 |
| 02 | 74.4 | 450.5 | 383.5 |
| 03 | 263.4 | 188.0 | 416.2 |
| 04 | 341.6 | 46.4 | 334.1 |
| 05 | 1109.8 | 70.7 | 394.3 |
| 06 | 745.3 | 75.4 | 140.8 |
| 07 | 2602.8 | 229.3 | 37.2 |
| 08 | 2882.3 | 366.0 | 9.1 |
| 09 | 1280.5 | 380.4 | 2.5 |
| 10 | 673.2 | 620.3 | 8.5 |
| 11 | 252.7 | 748.2 | 29.7 |
| 12 | 81.1 | 730.0 | 63.4 |

## Soja / milho / trigo: cdTipoSeguro (proxy de mitigação por seguro/Proagro?)

| cdTipoSeguro | n | vl_mi |
|---|---|---|
| 3 | 11537 | 7829.6 |
| 2 | 8831 | 3652.6 |
| 9 | 2899 | 3223.4 |
| 1 | 7093 | 2416.6 |

## Códigos sem descrição na API (precisam de tabela de domínio)

| campo | valor | n |
|---|---|---|
| Atividade | 1 | 38218 |
| Atividade | 2 | 13682 |
| cdModalidade | 01 | 38083 |
| cdModalidade | 37 | 6636 |
| cdModalidade | 31 | 5217 |
| cdModalidade | 60 | 696 |
| cdModalidade | 39 | 497 |
| cdModalidade | 38 | 407 |
| cdModalidade | 40 | 115 |
| cdModalidade | 55 | 74 |
| cdModalidade | 77 | 58 |
| cdModalidade | 65 | 48 |
| cdModalidade | 63 | 21 |
| cdModalidade | 11 | 20 |
| cdModalidade | 50 | 12 |
| cdModalidade | 10 | 7 |
| cdModalidade | 41 | 6 |
| cdModalidade | 67 | 3 |
| cdPrograma | 0001 | 21571 |
| cdPrograma | 0050 | 18498 |
| cdPrograma | 0999 | 11824 |
| cdPrograma | 0070 | 7 |
| cdTipoSeguro | 9 | 17791 |
| cdTipoSeguro | 2 | 12826 |
| cdTipoSeguro | 3 | 12680 |
| cdTipoSeguro | 1 | 8603 |

## codIbge (7 dígitos?) x cdEstado

| cdEstado | uf_ibge | n | invalidos |
|---|---|---|---|
| 19 | 41 | 51900 | 0 |

## Valores e área: zeros, negativos, formato

| vl_zero_ou_neg | area_zero | vl_falha_conversao | vl_com_virgula |
|---|---|---|---|
| 0 | 164 | 0 | 37845 |
