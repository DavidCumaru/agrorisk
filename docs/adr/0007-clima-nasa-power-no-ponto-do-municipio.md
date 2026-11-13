# ADR 0007 — Clima pela NASA POWER no ponto representativo de cada município

**Status:** aceito (2026-11-13)

## Contexto
O brief previa CHIRPS (chuva, ~5 km) e NASA POWER (temperatura, radiação), com a agregação
por município a definir: média dos pixels do polígono ou valor no centroide.

| | CHIRPS + média do polígono | POWER no ponto |
|---|---|---|
| Resolução | ~5 km (só chuva) | 0,5° × 0,625° (~55 × 65 km) |
| Variáveis | só precipitação | chuva, Tmax, Tmin, radiação, umidade |
| Volume | GeoTIFF/NetCDF diário global (dezenas de GB para 1991–hoje) | 1.191 chamadas de ~570 KB (215 MB em Parquet) |
| Dependências | rasterio/GDAL, recorte espacial | HTTP + shapely |

## Decisão
**MVP com a POWER para todas as variáveis, consultada num ponto por município.** O ponto é
o centroide geométrico, ou `representative_point()` quando o centroide cai fora do polígono
(5 dos 1.191 municípios, todos côncavos). O ponto é calculado já na ingestão, porque é
pré-requisito da coleta.

Por que ponto e não média do polígono: com uma grade de ~55 km, a maioria dos municípios
do Sul (mediana de 273 km²) cabe inteira numa célula. A média do polígono quase nunca
difere do valor da célula do centroide. A média de polígono só compensa com uma fonte fina
(CHIRPS, ERA5-Land).

## Consequências
- (+) Fluxo ponta a ponta em 15 minutos de carga, todas as variáveis consistentes na mesma fonte.
- (+) As features carregam sinal coerente com o PSR: soja com SPI-3 a ρ = -0,41 e dias > 32 °C no
  florescimento a +0,42 (Spearman, células com ≥ 5 apólices).
- (−) **Municípios vizinhos repetem valores:** os 1.191 municípios têm só **182 séries de
  clima distintas** (uma por célula da grade). O modelo vai enxergar o clima da região, não
  o do município. Isso também infla a correlação espacial dos erros, o que reforça a
  validação por blocos de mesorregião prevista na Fase 4.
- (−) **A geada quase não é capturada:** Tmin ≤ 2 °C a 2 m na média da célula ocorre em só
  ~3% das células de milho 2ª safra, embora a geada responda por 27% das indenizações dela.
- (−) **A chuva do MERRA-2 é a variável menos confiável:** 2023/24 sai como a safra mais
  seca do PR (SPI-3 = -1,75) sem perda equivalente no PSR.

## Próximos passos (registrados para as fases seguintes)
1. Validar a chuva da POWER contra CHIRPS (mensal) ou estações do INMET numa amostra de
   municípios, com 2021/22 e 2023/24 como casos de teste.
2. Avaliar uma fonte de Tmin mais fina (ERA5-Land a 0,1°) ou limiares de geada adaptados à
   grade, escolhidos com validação cruzada e não olhando o alvo.
