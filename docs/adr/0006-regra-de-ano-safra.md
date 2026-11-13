# ADR 0006 — Ano-safra por cultura, a partir do perfil sazonal de contratação

**Status:** aceito (2026-11-13)

## Contexto
O brief sugeria um ano-safra fixo de julho a junho. Isso funciona para culturas de verão, mas
erra no trigo: o crédito sai de janeiro a junho, o plantio é em maio–julho e a colheita em
outubro–novembro, então julho–junho partiria o mesmo trigo em duas safras. Além disso:
- a vigência do PSR começa na contratação, não no plantio (cruzamento proposta × vigência),
  e em 2006–2015 a vigência é uma data de carga (placeholder);
- a MDCR só tem o mês de emissão do crédito.

## Decisão
- **Data de referência:** `DT_PROPOSTA` no PSR (válida em todos os anos); mês de emissão na MDCR.
- **Regra** (seed `seed_calendario_safra`, uma linha por fonte × ciclo):
  `safra_inicio = ano + (desloc_antes se mês < corte, senão desloc_depois)`.
- **Corte** = início do ciclo de contratação, lido no vale do perfil mensal:

| Fonte | Ciclo | Corte | Antes / a partir | Evidência (perfil de `DT_PROPOSTA`, Sul, 2006–2025) |
|---|---|---|---|---|
| PSR | soja, milho 1ª | abril | −1 / 0 | pico jun–out; jan–mar = 2,1% |
| PSR | milho 2ª | julho | −1 / 0 | dez–mar = 90%; vale jun–ago |
| PSR | trigo | outubro | 0 / +1 | mar–jun = 85%; vale set–out |
| MDCR | soja | abril | −1 / 0 | emissão 2014–2025: jul–set = 64%; vale em jan |
| MDCR | milho (sem ciclo) | maio | −1 / 0 | PR = safrinha (pico nov–fev), RS/SC = verão (pico jul–set); vale conjunto em abr |
| MDCR | trigo | outubro | 0 / +1 | mar–jun = 72%; vale em set |

- **Rótulo:** convenção da Conab. Trigo plantado no ano t = safra t/t+1; milho 2ª plantado em
  jan–mar de t+1 = safra t/t+1.

## Consequências
- (+) Uma regra só, declarativa e versionada (seed). Mudar o calendário não exige mexer em SQL.
- (+) Aproxima a mesma safra climática no seguro e no crédito, o que é condição para juntar
  as duas fontes na Gold.
- (−) Contratos fora do ciclo típico (ex.: soja em jan–mar) caem na safra corrente; o volume
  é pequeno e está quantificado na tabela.
- (−) Milho na MDCR não tem ciclo. A divisão 1ª/2ª safra fica para a Gold, com proporções
  externas (PSR ou PAM).
