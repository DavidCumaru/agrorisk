# ADR 0011 — Cenários climáticos por reamostragem do clima histórico sobre a carteira atual

**Status:** aceito (2026-11-13)

## Contexto
A diretoria de riscos quer saber quanto da exposição de crédito de custeio está em risco em
cada município e cultura, e como isso muda em La Niña, El Niño e num ano severo. O modelo da
Fase 4 prevê a taxa de perda dado o clima da safra, mas o clima da próxima safra é desconhecido.

## Decisão

1. **Perda climática esperada = exposição × taxa de perda prevista × (1 − fração mitigada
   por seguro)**, como no brief.
   - **Exposição:** crédito de custeio da safra de referência (var `safra_referencia`,
     padrão 2025/26, a última com crédito completo: R$ 27,0 bi no PR, SC e RS).
   - **Fração mitigada:** var `fracao_mitigada_seguro`, padrão 0 (perda bruta). É parâmetro
     de política, não estimativa: o PSR mede só o seguro subvencionado e não temos o Proagro.
     A perda líquida é linear na fração, então o BI pode recalculá-la para qualquer valor.
2. **Simulação por reamostragem.** Para cada município × ciclo, as features conhecidas no
   plantio da safra de referência ficam fixas, e o bloco climático (clima da safra e estado
   do ENSO) é trocado pelo clima realizado de cada safra de 1991 a 2024. Cada troca é um ano
   simulado: "se o clima de 2021/22 se repetisse sobre a carteira de hoje".
   São 1.191 municípios × 4 ciclos × 34 anos = 161.976 simulações.
   - **Por que reamostrar, e não sortear variáveis isoladas:** preserva a correlação entre
     as variáveis de clima e entre municípios no mesmo ano (a seca de 2021/22 atingiu o Sul
     inteiro), que é o que gera o risco agregado.
3. **Cenários** (dim_cenario):
   - **base:** média das safras 1991–2020 (normal climatológica);
   - **la_nina / el_nino:** média das safras daquela fase na primavera (10 e 12 safras);
   - **estresse_p95:** P95 da perda anual em todos os anos simulados (o ano ruim de 1 em 20).
4. **Agregação no dbt, ano a ano.** O P95 de uma UF ou do Sul é o quantil da soma anual, e
   não a soma dos P95 municipais. Somar quantis ignora que os municípios não têm o ano ruim
   juntos; a diferença (benefício de diversificação) é uma saída explícita.
5. **Milho:** a MDCR não separa 1ª e 2ª safra. O crédito é dividido pela participação de cada
   ciclo na área de milho do município (último ano da PAM; fallback UF).
6. **Taxas limitadas a [0, 100%] no modelo registrado.** Fora da distribuição (milho 2ª no
   RS, quase sem safrinha) o GLM extrapolava até 163%, e o P90 quantílico saía negativo. O
   scoring registra quantas previsões batem no limite (32 no teto; 262 no piso do P90).
7. **Orquestração:** o modelo é carregado de um bundle exportado da versão `champion` do
   registro (o registro guarda caminhos do host, que o container não resolve). O scoring
   roda num venv com as mesmas versões do treino (geradas do `uv.lock`). A DAG `score_risco`
   é disparada pelo Asset da Gold.

## Resultados (safra 2025/26, Sul, todas as culturas)

| Cenário | Perda esperada | Taxa | P95 diversificado | Benefício de diversificação | Top 10% dos municípios |
|---|---|---|---|---|---|
| Base | R$ 643 mi | 2,38% | R$ 1,25 bi | 16% | 42% da perda |
| La Niña | R$ 1,06 bi (+64%) | 3,92% | R$ 2,25 bi | 19% | 46% |
| El Niño | R$ 628 mi | 2,33% | R$ 1,19 bi | 20% | 41% |
| Estresse P95 | R$ 1,43 bi | 5,30% | — | 26% | 46% |

## Consequências
- (+) A resposta à pergunta de negócio vem por município × cultura × cenário, com a soma
  reconciliada ao centavo com o crédito da safra (teste `assert_score_reconcilia_credito`).
- (+) O benefício de diversificação baixo (16–26%) quantifica o risco sistêmico: limites
  por município, sozinhos, não protegem contra um ano de La Niña.
- (−) **Os valores subestimam os extremos.** Na validação, o modelo previu 64% da perda da
  seca de 2021/22, e a geada não é capturada. A coluna `perda_esperada_p90_modelo` dá o
  limite superior com a incerteza do modelo.
- (−) Os cenários ENSO têm 10 a 12 safras cada; a perda esperada condicional tem erro de
  amostragem relevante.
- (−) A taxa de perda do seguro é um proxy de choque de renda do produtor, não PD: a perda
  "do crédito" é uma estimativa de exposição a choque climático, não de inadimplência.
