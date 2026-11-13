# ADR 0008 — Janelas fenológicas: plantio de referência do ZARC + fases em dias após o plantio

**Status:** aceito (2026-11-13)

## Contexto
O mesmo total de chuva tem efeitos opostos conforme a fase: seca no enchimento derruba a
soja; chuva na colheita derruba o trigo. As features precisam ser medidas **por janela
fenológica**, e o brief manda usar o calendário do ZARC. O ZARC publica, por município ×
cultura × grupo de ciclo × solo × nível de manejo, o risco (20, 30 ou 40%) de plantar em cada
decêndio. Ele não publica a data de plantio "típica" nem as fases.

## Decisão
1. **Tábua de referência única: safra 2025/26.** As janelas do ZARC são climatológicas e
   mudam pouco entre portarias. Uma tábua serve para 1991–2025, e a safra é parâmetro da ingestão.
2. **Plantio de referência = quantil dos decêndios de risco 20%**, juntando todas as
   combinações de grupo, solo e manejo, calculado num índice circular (seed_ciclo) para janelas
   que cruzam o ano. O quantil por ciclo foi escolhido com evidência do próprio projeto:
   - soja e milho 1ª: **0,25** (início da janela, outubro). Crédito (MDCR) e propostas (PSR)
     têm pico em agosto, um a dois meses antes do plantio; a mediana daria novembro.
   - milho 2ª e trigo: **0,5** (janeiro; abril no norte do PR e junho no RS e SC). Com 0,25,
     a safrinha cairia em dezembro, antes da colheita da soja.
3. **Fases em dias após o plantio** (seed_fenologia): estabelecimento, vegetativo,
   florescimento, enchimento e colheita, com durações típicas de cultivares de ciclo médio.
   São aproximações agronômicas, declaradas como tal.
4. **A mesma data de plantio em todos os anos.** O objetivo é comparar o clima de cada safra
   na mesma janela do calendário, não reconstruir o plantio real (que não é observado).
5. **Sem zoneamento no município** (milho 2ª fora do PR = 792; trigo = 137; milho 1ª = 9): mediana
   da UF, ou do escopo. Fica registrado em `origem_plantio`.
6. **Variáveis pré-safra separadas das realizadas.** O ONI do plantio usa um mês depois do
   plantio. Para o modelo de decisão de crédito existe `oni_pre_plantio`, da estação que
   termina no mês anterior ao plantio, para não haver vazamento.

## Consequências
- (+) Regras declarativas e versionadas (seeds). Mudar o quantil ou as fases não exige SQL.
- (+) Testes pegam a quebra mais provável, renomeação de cultura no ZARC (já aconteceu:
  "Milho" → "Milho 1ª Safra", "Trigo Sequeiro" → "Trigo"), por meio de
  `assert_zarc_todos_ciclos_zoneados`.
- (−) Anos de plantio atrasado ou adiantado (ex.: seca no plantio) não são refletidos.
- (−) Fases fixas ignoram o grupo de maturação. Um refinamento natural é usar o grupo de
  ciclo do ZARC para esticar ou encurtar as fases.
